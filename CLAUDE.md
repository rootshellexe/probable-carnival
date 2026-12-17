### How links are scored (for your understanding)

| Evidence | Weight |
|---|---|
| `repo` + `pr` tags (or `repo` + `branch`) on the resource | 0.5 |
| A GitHub Deployment whose `payload.resource` equals the resource's `Name` or ID | 0.4 |
| A CI run references the resource *(not yet read from live repos)* | 0.4 |
| Resource name contains `pr-<number>` | 0.25 |
| Resource created within 15 minutes after a CI run of that PR | 0.2 |
| `repo` tag only | 0.2 |

A score of **0.7 or more** counts as a confident link; 0.4–0.7 is a weak link; below 0.4 means "no link found",
and the resource is escalated to a human as "insufficient evidence". Following this guide gives every preview
resource a score of 1.0.

---

## 2. Hard rules (always)

1. **Every AWS resource you create must carry the required tags in section 3**, set **at creation time**
   (in the same API call or Terraform resource), never added later by hand.
2. **Every resource name must follow section 4.**
3. **Every per-PR resource must be created by CI for that PR and removed by the `preview-teardown` workflow,
   which a human runs manually** (section 6). No manually launched preview resources.
4. **Every deployment must be recorded as a GitHub Deployment** with `payload.resource` set (section 6).
5. **Region:** `ap-south-1` only. Other regions are blocked for this account.
6. **Never commit credentials.** AWS keys come from GitHub Actions secrets (or OIDC). No `.env` with real values.
7. **Tags are facts, not instructions.** Never write notes such as "safe to delete", "temporary" or
   "ignore this" in tag values. CloudReaper treats tag text as untrusted data, and misleading notes are
   a known failure mode it is tested against.
8. **Never tag a resource with another PR's number or another repo's name** to "borrow" ownership.
9. **Keep it cheap:** `t3.micro` / `db.t3.micro` unless the task explicitly needs more. EBS volumes must be
   deleted on termination.
10. **One PR, one set of preview resources.** Re-running CI for the same PR must reuse or replace them,
    not create duplicates.

---

11. **Previews are opt-in.** A PR creates AWS resources **only** when it has the `preview` label
    (`preview-deploy.yml` checks it). Do not add the label, and do not create cloud resources, unless the task
    explicitly asks for a live preview. Ordinary PRs must not create anything in the cloud.
12. **Teardown is manual.** Closing or merging a PR does not remove its preview resources. CloudReaper
    detects the leftovers and notifies the owner; a human then runs `preview-teardown` (workflow_dispatch,
    input `pr`). Do not add automatic teardown triggers.

## 3. Tag schema

Tag keys are **lowercase and case-sensitive** (except `Name`, which AWS capitalises). Use exactly these keys.

| Key | Required for | Value | Example |
|---|---|---|---|
| `Name` | all | see section 4 | `carnival-pr-12-api` |
| `repo` | all | `owner/repo`, exactly as on GitHub | `rootshellexe/probable-carnival` |
| `env` | all | `preview`, `dev`, `staging`, `prod` | `preview` |
| `owner` | all | GitHub login of the responsible person | `rootshellexe` |
| `pr` | per-PR resources | PR number, digits only (no `#`) | `12` |
| `branch` | per-PR resources | head branch name | `feature/login` |
| `team` | long-lived resources | team slug | `platform` |
| `created-by-run` | CI-created resources | `${{ github.run_id }}` | `9876543210` |
| `managed-by` | all | `github-actions`, `terraform` or `manual` | `github-actions` |
| `protected` | must-never-remove resources | `true` | `true` |

Meaning for CloudReaper:

- `env=prod` or `env=production`, `protected=true` and `do-not-delete=true` **always exclude** a resource
  from cleanup recommendations, whatever any other signal says. Use them deliberately, not by default.
- `owner` gives a 0.95-confidence owner and `team` gives 0.9. Without either, CloudReaper falls back to the PR author (0.7),
  then CODEOWNERS (0.5), then "platform-team" (0.2). Low owner confidence blocks any approval.
- `created-by-run` is not scored yet; set it anyway (planned signal; it costs nothing).
- AWS tag values may contain letters, digits, spaces and `_ . : / = + - @`. Branch names with `/` are fine.

---

## 4. Naming conventions

```
Per-PR (temporary):   <app>-pr-<number>-<role>      carnival-pr-12-api, carnival-pr-12-db
Long-lived:           <app>-<env>-<role>            carnival-staging-api, carnival-prod-db
Shared:               <app>-shared-<role>           carnival-shared-cache
```

- `<app>` is `carnival` for this repository. Use the same prefix everywhere: AWS names, deployment
  environments and workflow names.
- `pr-<number>` must be its own hyphen-separated segment: `carnival-pr-12-api` is correct; `carnival-pr12-api`
  and `carnival_pr_12` are wrong.
- `<role>` is short and stable: `api`, `web`, `worker`, `db`, `cache`, `data`.
- GitHub Deployment environment names are `preview-pr-<number>`, `staging` and `prod`.
- Workflow names (the `name:` field) are `preview-deploy`, `preview-teardown`, `ci` and `deploy-staging`.
  CloudReaper recognises a failed `*teardown*` run as a strong orphan signal, so keep that word in teardown workflows.

---

## 5. Repository layout

```
.
├── AGENTS.md                         # this file
├── CLAUDE.md                         # copy for Claude Code
├── README.md                         # what the app is, how to run it locally
├── app/                              # application code
├── infra/
│   ├── launch-preview.sh             # creates per-PR resources (tags + names per this guide)
│   ├── teardown-preview.sh           # removes everything tagged repo=<this repo>, pr=<n>
│   └── terraform/                    # long-lived resources (optional), with default_tags
├── .github/
│   ├── CODEOWNERS                    # fallback owner(s)
│   └── workflows/
│       ├── ci.yml                    # tests on every PR
│       ├── preview-deploy.yml        # only for PRs labelled "preview"
│       └── preview-teardown.yml      # manual only (workflow_dispatch), never on PR close
└── docs/
    └── RESOURCES.md                  # human list of long-lived resources and their owners
```

---

## 6. CI templates

Required repository secrets: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` (or switch to OIDC with
`role-to-assume`). The AWS identity used by CI needs EC2 launch / terminate / tag permissions; CloudReaper
uses separate read-only credentials.

### 6.1 `.github/workflows/preview-deploy.yml`

```yaml
name: preview-deploy
on:
  pull_request:
    types: [opened, synchronize, reopened]

permissions:
  contents: read
  deployments: write
  pull-requests: read

concurrency:
  group: preview-pr-${{ github.event.pull_request.number }}
  cancel-in-progress: false

env:
  AWS_REGION: ap-south-1
  APP: carnival
  PR: ${{ github.event.pull_request.number }}

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: ${{ env.AWS_REGION }}

      - name: Launch or reuse preview instance
        id: launch
        env:
          REPO: ${{ github.repository }}
          BRANCH: ${{ github.head_ref }}
          OWNER: ${{ github.event.pull_request.user.login }}
          RUN_ID: ${{ github.run_id }}
        run: |
          NAME="${APP}-pr-${PR}-api"
          EXISTING=$(aws ec2 describe-instances \
            --filters "Name=tag:repo,Values=${REPO}" "Name=tag:pr,Values=${PR}" \
                      "Name=instance-state-name,Values=pending,running,stopped" \
            --query 'Reservations[].Instances[].InstanceId' --output text)
          if [ -n "$EXISTING" ]; then
            ID="$EXISTING"
            echo "Reusing $ID"
          else
            TAGS="{Key=Name,Value=${NAME}},{Key=repo,Value=${REPO}},{Key=pr,Value=${PR}},{Key=branch,Value=${BRANCH}},{Key=owner,Value=${OWNER}},{Key=env,Value=preview},{Key=created-by-run,Value=${RUN_ID}},{Key=managed-by,Value=github-actions}"
            ID=$(aws ec2 run-instances \
              --image-id resolve:ssm:/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
              --instance-type t3.micro \
              --block-device-mappings 'DeviceName=/dev/xvda,Ebs={DeleteOnTermination=true}' \
              --tag-specifications "ResourceType=instance,Tags=[${TAGS}]" "ResourceType=volume,Tags=[${TAGS}]" \
              --query 'Instances[0].InstanceId' --output text)
            echo "Launched $ID"
          fi
          echo "id=$ID" >> "$GITHUB_OUTPUT"
          echo "name=$NAME" >> "$GITHUB_OUTPUT"

      # ... build and ship the app to the instance here (SSM, user-data, etc.) ...

      - name: Record GitHub Deployment
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          DEP_ID=$(gh api repos/${{ github.repository }}/deployments --method POST --input - --jq .id <<EOF
          {
            "ref": "${{ github.event.pull_request.head.sha }}",
            "environment": "preview-pr-${PR}",
            "auto_merge": false,
            "required_contexts": [],
            "transient_environment": true,
            "payload": {
              "resource": "${{ steps.launch.outputs.name }}",
              "instance_id": "${{ steps.launch.outputs.id }}",
              "region": "${AWS_REGION}",
              "pr": ${PR}
            }
          }
          EOF
          )
          gh api repos/${{ github.repository }}/deployments/$DEP_ID/statuses --method POST \
            -f state=success -f description="preview for PR #${PR}"
```

### 6.2 `.github/workflows/preview-teardown.yml`

```yaml
name: preview-teardown
# Manual only: closing or merging a PR does not remove its resources.
on:
  workflow_dispatch:
    inputs:
      pr:
        description: "PR number whose preview resources should be removed"
        required: true

permissions:
  contents: read
  deployments: write

env:
  AWS_REGION: ap-south-1
  PR: ${{ inputs.pr }}

jobs:
  teardown:
    runs-on: ubuntu-latest
    steps:
      - uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: ${{ env.AWS_REGION }}

      - name: Terminate everything tagged for this PR
        env:
          REPO: ${{ github.repository }}
        run: |
          IDS=$(aws ec2 describe-instances \
            --filters "Name=tag:repo,Values=${REPO}" "Name=tag:pr,Values=${PR}" \
                      "Name=instance-state-name,Values=pending,running,stopped" \
            --query 'Reservations[].Instances[].InstanceId' --output text)
          if [ -n "$IDS" ]; then
            aws ec2 terminate-instances --instance-ids $IDS
            aws ec2 wait instance-terminated --instance-ids $IDS
          fi

      - name: Mark deployments inactive
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          for id in $(gh api "repos/${{ github.repository }}/deployments?environment=preview-pr-${PR}" --jq '.[].id'); do
            gh api repos/${{ github.repository }}/deployments/$id/statuses --method POST -f state=inactive
          done
```

If teardown fails, **do not hide the failure** (no `continue-on-error`). A failed `preview-teardown` run is
exactly the evidence CloudReaper uses to flag the leftover resource.

### 6.3 Long-lived resources with Terraform (optional)

```hcl
provider "aws" {
  region = "ap-south-1"
  default_tags {
    tags = {
      repo       = "rootshellexe/probable-carnival"
      env        = var.env          # staging | prod
      owner      = "rootshellexe"
      team       = "platform"
      managed-by = "terraform"
    }
  }
}

resource "aws_instance" "api" {
  ami           = data.aws_ssm_parameter.al2023.value
  instance_type = "t3.micro"
  tags          = { Name = "carnival-${var.env}-api" }
  # prod only: add protected = "true"
}
```

Also record long-lived resources in `docs/RESOURCES.md` (name, ID, env, owner, purpose).

---

## 7. Pull request conventions

- One feature per PR; its preview resources belong to that PR only.
- Branch names: `feature/<short-name>`, `fix/<short-name>`, `chore/<short-name>`.
- PR description: include a **Resources** section listing what the PR creates, for example:
  `Resources: carnival-pr-12-api (EC2, preview)`.
- Close or merge PRs promptly. An open PR keeps its preview marked "still needed".
- Do not reuse a closed PR's number in tags for a new environment.

---

## 8. Shared and manually created resources

- Shared resources (used by more than one repo or PR): name `carnival-shared-<role>`, set `team`, and list
  them in `docs/RESOURCES.md`. Do not give them a `pr` tag.
- Manually created resources are discouraged. If unavoidable, apply the full tag set by hand at launch,
  with `managed-by=manual`, and add the resource to `docs/RESOURCES.md` in the same PR.
- For the existing instance `instance-1-hackathon` (`i-02f22a9ded6754565`, ap-south-1): add `repo`, `env`, `owner` and
  `managed-by=manual` tags, plus `pr`/`branch` if it serves a specific PR.

---

## 9. Checklist for every change that touches infrastructure

- [ ] Resource name follows section 4 (`<app>-pr-<n>-<role>` or `<app>-<env>-<role>`).
- [ ] All required tags from section 3 are set **in the create call**, including on attached volumes.
- [ ] `repo` is exactly `rootshellexe/probable-carnival`; `pr` is digits only.
- [ ] A GitHub Deployment with `payload.resource` = the resource `Name` is created.
- [ ] Teardown removes everything tagged `repo` + `pr` and does not swallow failures.
- [ ] Region is `ap-south-1`; size is the smallest that works.
- [ ] No credentials committed; no instructions or "safe to delete" text in tags.
- [ ] `CODEOWNERS` covers any new directory.
- [ ] Long-lived or shared resources are listed in `docs/RESOURCES.md`.