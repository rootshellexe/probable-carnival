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
#   GITHUB_SHA - PR head commit SHA (for cloning the correct revision)

: "${APP:?APP not set}"
: "${PR:?PR not set}"
: "${REPO:?REPO not set}"
: "${BRANCH:?BRANCH not set}"
: "${OWNER:?OWNER not set}"
: "${RUN_ID:?RUN_ID not set}"
: "${AWS_REGION:?AWS_REGION not set}"
: "${GITHUB_SHA:?GITHUB_SHA not set}"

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
  
  # Build tag specification in the required format for both instance and volume
  TAG_SPEC="ResourceType=instance,Tags=[{Key=Name,Value=${NAME}},{Key=repo,Value=${REPO}},{Key=pr,Value=${PR}},{Key=branch,Value=${BRANCH}},{Key=owner,Value=${OWNER}},{Key=env,Value=preview},{Key=created-by-run,Value=${RUN_ID}},{Key=managed-by,Value=github-actions}]"
  
  # User-data script to install python3, git, clone the repo at the PR's head SHA,
  # and run app/server.py on port 8080 as a systemd service.
  # No secrets in user-data. The repo is public; if private, skip clone and start placeholder.
  read -r -d '' USER_DATA <<'EOF' || true
#!/bin/bash
set -euo pipefail

# Install python3 and git
dnf install -y python3 git

# Clone the repository at the PR's head SHA
REPO_URL="https://github.com/${REPO}.git"
CLONE_DIR="/opt/carnival"
git clone "${REPO_URL}" "${CLONE_DIR}"
cd "${CLONE_DIR}"
git checkout "${GITHUB_SHA}"

# Create systemd service for the app
cat > /etc/systemd/system/carnival.service <<'SVC'
[Unit]
Description=Carnival HTTP Server
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/carnival/app
ExecStart=/usr/bin/python3 server.py
Restart=on-failure
RestartSec=5
Environment=PORT=8080

[Install]
WantedBy=multi-user.target
SVC

# Start and enable the service
systemctl daemon-reload
systemctl enable --now carnival
EOF

  # Substitute variables in user-data
  USER_DATA="${USER_DATA//\$\{REPO\}/${REPO}}"
  USER_DATA="${USER_DATA//\$\{GITHUB_SHA\}/${GITHUB_SHA}}"
  
  # Base64 encode user-data for AWS
  USER_DATA_B64=$(echo "${USER_DATA}" | base64 -w0)
  
  ID=$(aws ec2 run-instances \
    --region "${AWS_REGION}" \
    --image-id resolve:ssm:/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
    --instance-type t3.micro \
    --block-device-mappings 'DeviceName=/dev/xvda,Ebs={DeleteOnTermination=true}' \
    --tag-specifications "${TAG_SPEC}" "ResourceType=volume,Tags=[{Key=Name,Value=${NAME}},{Key=repo,Value=${REPO}},{Key=pr,Value=${PR}},{Key=branch,Value=${BRANCH}},{Key=owner,Value=${OWNER}},{Key=env,Value=preview},{Key=created-by-run,Value=${RUN_ID}},{Key=managed-by,Value=github-actions}]" \
    --user-data "${USER_DATA_B64}" \
    --query 'Instances[0].InstanceId' \
    --output text)
  echo "Launched instance: $ID"
fi

# Output for GitHub Actions
if [ -n "${GITHUB_OUTPUT:-}" ]; then
  echo "id=${ID}" >> "${GITHUB_OUTPUT}"
  echo "name=${NAME}" >> "${GITHUB_OUTPUT}"
else
  echo "id=${ID}"
  echo "name=${NAME}"
fi