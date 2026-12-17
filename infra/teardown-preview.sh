#!/usr/bin/env bash
# Terminate all instances tagged for a specific PR.
# This script is called from the preview-teardown.yml workflow.
# It removes everything tagged with repo=<this repo> and pr=<PR number>.

set -euo pipefail

# Required environment variables (set by workflow):
#   PR   - pull request number
#   REPO - GitHub repository (owner/repo)
#   AWS_REGION - AWS region (ap-south-1)

: "${PR:?PR not set}"
: "${REPO:?REPO not set}"
: "${AWS_REGION:?AWS_REGION not set}"

echo "Finding instances for PR #${PR} in repo ${REPO}..."
IDS=$(aws ec2 describe-instances \
  --region "${AWS_REGION}" \
  --filters "Name=tag:repo,Values=${REPO}" \
            "Name=tag:pr,Values=${PR}" \
            "Name=instance-state-name,Values=pending,running,stopped" \
  --query 'Reservations[].Instances[].InstanceId' \
  --output text)

if [ -n "$IDS" ]; then
  echo "Terminating instances: $IDS"
  aws ec2 terminate-instances --region "${AWS_REGION}" --instance-ids $IDS
  echo "Waiting for termination..."
  aws ec2 wait instance-terminated --region "${AWS_REGION}" --instance-ids $IDS
  echo "All instances terminated."
else
  echo "No instances found for PR #${PR}."
fi