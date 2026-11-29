#!/bin/sh
# AWS Lambda entry point (handler "run.sh", AWS_LAMBDA_EXEC_WRAPPER=/opt/bootstrap).
# The Lambda Web Adapter layer forwards each invocation to this Uvicorn server.
# APP_MODULE selects the app: app.main:app (API) or app.aws.worker:app (worker).
set -eu
export PYTHONPATH="${LAMBDA_TASK_ROOT:-/var/task}"
exec python3 -m uvicorn "${APP_MODULE:-app.main:app}" \
    --host 127.0.0.1 --port "${PORT:-8000}" \
    --proxy-headers --no-server-header
