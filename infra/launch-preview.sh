#!/usr/bin/env bash
# Launch or reuse a preview instance for a PR.
# This script is called from the preview-deploy.yml workflow.
# It creates an EC2 instance with all required tags per the CloudReaper agent guide.

set -euo pipefail

# Required environment variables (set by workflow):
#   APP - application name (e.g., carnival)
#   PR  - pull request number
#   REPO - GitHub repository (owner/repo)
#   BRANCH - head branch name
#   OWNER - PR author GitHub login
#   RUN_ID - GitHub Actions run ID
#   AWS_REGION - AWS region (ap-south-1)

: "${APP:?APP not set}"
: "${PR:?PR not set}"
: "${REPO:?REPO not set}"
: "${BRANCH:?BRANCH not set}"
: "${OWNER:?OWNER not set}"
: "${RUN_ID:?RUN_ID not set}"
: "${AWS_REGION:?AWS_REGION not set}"

NAME="${APP}-pr-${PR}-api"

echo "Looking for existing instance for PR #${PR}..."
EXISTING=$(aws ec2 describe-instances \
  --region "${AWS_REGION}" \
  --filters "Name=tag:repo,Values=${REPO}" \
            "Name=tag:pr,Values=${PR}" \
            "Name=instance-state-name,Values=pending,running,stopped" \
  --query 'Reservations[].Instances[].InstanceId' \
  --output text)

if [ -n "$EXISTING" ]; then
  ID="$EXISTING"
  echo "Reusing existing instance: $ID"
else
  echo "Launching new instance: $NAME"
  TAGS="Key=Name,Value=${NAME} Key=repo,Value=${REPO} Key=pr,Value=${PR} Key=branch,Value=${BRANCH} Key=owner,Value=${OWNER} Key=env,Value=preview Key=created-by-run,Value=${RUN_ID} Key=managed-by,Value=github-actions"
  ID=$(aws ec2 run-instances \
    --region "${AWS_REGION}" \
    --image-id resolve:ssm:/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
    --instance-type t3.micro \
    --block-device-mappings 'DeviceName=/dev/xvda,Ebs={DeleteOnTermination=true}' \
    --tag-specifications "ResourceType=instance,Tags=[${TAGS}]" "ResourceType=volume,Tags=[${TAGS}]" \
    --query 'Instances[0].InstanceId' \
    --output text)
  echo "Launched instance: $ID"
fi

# Output for GitHub Actions
echo "id=$ID"
echo "name=$NAME"