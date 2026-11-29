#!/usr/bin/env bash
# Build the AWS Lambda deployment package (python3.12, arm64) as build/lambda.zip.
#
# The same zip runs both functions (API and worker); APP_MODULE picks the app.
# Dependencies come from uv.lock, installed as Linux arm64 wheels, so the build
# works on macOS and Linux. Migrations are not part of the package: the deploy
# workflow runs scripts/prestart.sh before updating the functions.
set -euo pipefail

cd "$(dirname "$0")/.."

BUILD_DIR="build"
PKG_DIR="${BUILD_DIR}/lambda"
ZIP_FILE="${BUILD_DIR}/lambda.zip"
# Lambda limits: unzipped package (layers included) and direct zip upload.
MAX_UNZIPPED_MB=250
MAX_ZIP_MB=50

rm -rf "${PKG_DIR}" "${ZIP_FILE}"
mkdir -p "${PKG_DIR}"

echo "Exporting locked runtime dependencies..."
# boto3/botocore come with the Lambda python3.12 runtime (about 8 MB of zip),
# which keeps the package under the 50 MB direct-upload limit.
uv export --frozen --no-dev --no-emit-project --quiet \
    --no-emit-package boto3 --no-emit-package botocore --no-emit-package s3transfer \
    --output-file "${BUILD_DIR}/requirements-lambda.txt"

echo "Installing Linux arm64 wheels..."
uv pip install --quiet \
    --python-platform aarch64-manylinux_2_28 \
    --python-version 3.12 \
    --target "${PKG_DIR}" \
    --requirement "${BUILD_DIR}/requirements-lambda.txt"

# A few pure-Python dependencies (e.g. dkimpy) ship only as source and are
# built locally. Make sure no compiled extension was built for the host OS.
bad_binaries=$(find "${PKG_DIR}" -type f \( -name "*.so" -o -name "*.so.*" -o -name "*.dylib" \) \
    -exec file {} + | grep -v "ELF 64-bit LSB.*ARM aarch64" || true)
if [ -n "${bad_binaries}" ]; then
    echo "Found compiled files that are not Linux arm64:" >&2
    echo "${bad_binaries}" >&2
    exit 1
fi

echo "Copying application code..."
cp -R app "${PKG_DIR}/app"
rm -rf "${PKG_DIR}/app/email-templates/src"
cp scripts/lambda/run.sh "${PKG_DIR}/run.sh"
chmod 755 "${PKG_DIR}/run.sh"
find "${PKG_DIR}" -type d -name "__pycache__" -prune -exec rm -rf {} +

# /var/task is read-only on Lambda, so Python cannot cache bytecode there.
# Precompile with Python 3.12 (same bytecode as the runtime) to cut cold starts.
echo "Precompiling bytecode..."
uv run --no-project --python 3.12 python -m compileall -q -j 0 \
    --invalidation-mode unchecked-hash "${PKG_DIR}" >/dev/null

size_mb=$(du -sm "${PKG_DIR}" | cut -f1)
echo "Unzipped size: ${size_mb} MB (limit ${MAX_UNZIPPED_MB} MB)"
if [ "${size_mb}" -ge "${MAX_UNZIPPED_MB}" ]; then
    echo "Package is too large for Lambda." >&2
    exit 1
fi

(cd "${PKG_DIR}" && zip -qr9 -X ../lambda.zip .)

zip_mb=$(( $(wc -c < "${ZIP_FILE}") / 1024 / 1024 ))
echo "Built ${ZIP_FILE} (${zip_mb} MB, direct upload limit ${MAX_ZIP_MB} MB)"
if [ "${zip_mb}" -ge "${MAX_ZIP_MB}" ]; then
    echo "Zip is too large to upload directly. Drop unused dependencies, or upload it to S3 and use --s3-bucket/--s3-key." >&2
    exit 1
fi
