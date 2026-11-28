#!/usr/bin/env bash
# Compile MJML email templates (app/email-templates/src) to HTML (app/email-templates/build).
# The compiled HTML is committed so the app has no Node.js runtime dependency.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p app/email-templates/build
for src in app/email-templates/src/*.mjml; do
  out="app/email-templates/build/$(basename "${src%.mjml}").html"
  npx -y mjml@4.15.3 "$src" -o "$out"
  echo "built $out"
done
