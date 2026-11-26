#!/usr/bin/env bash
# One-off deploy job: apply migrations, then seed the initial SUPER user.
# Run it once per release (Compose `prestart` service / Kubernetes Job),
# never from every API replica.
set -euo pipefail

echo "Applying database migrations..."
alembic upgrade head

echo "Seeding initial data..."
python -m app.db.initial_data

echo "Prestart complete."
