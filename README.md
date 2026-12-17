# Carnival

A simple demo web application for demonstrating CloudReaper integration.

## Overview

This is a minimal Python HTTP server (`carnival`) that exposes a `/health` endpoint. It's designed to be deployed as a preview environment for each pull request, with infrastructure managed by GitHub Actions workflows that follow the CloudReaper agent guide.

## Running locally

```bash
cd app
pip install -r requirements.txt
python server.py
```

The server will start on `http://localhost:8080` (or the port specified by the `PORT` environment variable).

## Endpoints

- `GET /health` - Returns `{"status": "ok"}` for health checks

## Testing

```bash
cd app
python -m pytest test_server.py -v
```

Tests use a dynamic port (no fixed port) and run the server in a daemon thread for fast, reliable execution.

## CloudReaper Integration

This repository follows the [CloudReaper Agent Guide](AGENTS.md) for infrastructure tagging and naming conventions. Preview environments are automatically created and destroyed via GitHub Actions workflows:

- **preview-deploy.yml** - Creates a `t3.micro` EC2 instance tagged with `repo`, `pr`, `branch`, `owner`, `env=preview` when a PR is opened/synchronized/reopened
- **preview-teardown.yml** - Manual only (Actions → Run workflow, enter PR number): terminates the instance and marks deployments inactive. Closing/merging a PR leaves resources running so CloudReaper can detect them

All AWS resources use region `ap-south-1` and instance type `t3.micro`.

## Repository Structure

```
.
├── AGENTS.md              # CloudReaper agent guide
├── CLAUDE.md              # Copy for Claude Code
├── README.md              # This file
├── app/                   # Application code
│   ├── server.py          # HTTP server with /health endpoint
│   ├── test_server.py     # Tests
│   └── requirements.txt   # Python dependencies
├── infra/
│   ├── launch-preview.sh  # Creates per-PR resources
│   └── teardown-preview.sh # Removes per-PR resources
├── .github/
│   ├── CODEOWNERS         # Fallback owners
│   └── workflows/
│       ├── ci.yml              # Runs tests on every PR
│       ├── preview-deploy.yml  # Deploys preview environment
│       └── preview-teardown.yml # Tears down preview environment
└── docs/
    └── RESOURCES.md       # Long-lived resources documentation
```