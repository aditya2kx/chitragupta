#!/usr/bin/env bash
# One-time, idempotent provisioning for wage-advance proof files (Issue #623). Run from a
# machine with ADC (python3 scripts/gcp_access_probe.py → adc_ready). Safe to re-run.
set -euo pipefail

PROJECT=jarvis-bhaga-prod
REGION=us-central1
BUCKET=jarvis-payroll-advance-docs
CONSOLE_SA=887772634501-compute@developer.gserviceaccount.com

gcloud storage buckets describe "gs://$BUCKET" --project "$PROJECT" >/dev/null 2>&1 \
  || gcloud storage buckets create "gs://$BUCKET" --project "$PROJECT" --location "$REGION" \
       --uniform-bucket-level-access --public-access-prevention

# Payroll records: the console may add and read files but never delete them.
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member "serviceAccount:$CONSOLE_SA" \
  --role roles/storage.objectCreator >/dev/null
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member "serviceAccount:$CONSOLE_SA" \
  --role roles/storage.objectViewer >/dev/null

echo "advance-docs: provisioned (bucket=gs://$BUCKET sa=$CONSOLE_SA)"
