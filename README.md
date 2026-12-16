# CloudReaper: POC

Context-aware cloud resource lifecycle intelligence. This is the **Phase 2 read-only prototype** from the project
plan: it links cloud resources to the Git work that created them, finds a likely owner, explains whether a resource
may have outlived its purpose, and routes it to a person. **It never deletes anything.**

## Run

```powershell
.\run.ps1            # http://localhost:8000
.\run.ps1 -Rebuild   # after changing the frontend
.\run.ps1 -Test      # backend tests
```

The first start runs a scan automatically. Enter your name and role at the top right before making decisions.

Frontend dev with hot reload (optional): `cd frontend; npm run dev` → http://localhost:5173 (proxies `/api` to :8000).

## Configure (`.env`)

| Key | Purpose |
|---|---|
| `DATA_SOURCES` | `live_aws`, `demo` or both. Demo resources are labelled **SIMULATED** everywhere. |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_REGIONS` | Live read-only scan. |
| `GITHUB_TOKEN` / `GITHUB_REPOS` | Real repos (`owner/repo,owner/repo`). Empty = simulated repos. |
| `GEMINI_API_KEY` / `LLM_MODEL` | AI reasoning. Empty = offline rule-based stand-in (shown in the UI). |
| `MIN_AGE_HOURS`, `OWNER_CONFIDENCE_THRESHOLD`, `ROLLOUT_PHASE` | Policy defaults; scope is editable on the Setup page. |

Restart after editing `.env`.

## How it works

Five agents run per resource. Every claim they make is labelled **OBSERVED**, **INFERRED** or **AI_ASSESSED**, and
the step is stored as an execution trace.

| Agent | Does | AI? |
|---|---|---|
| Infrastructure Monitoring | Inventory, state, tags, age, CloudWatch utilisation, cost estimate | No |
| Workflow Intelligence | Weighted resource → repo / PR / CI links (tag 0.5, deployment 0.4, CI reference 0.4, name 0.25, timing 0.2) | No |
| Ownership Intelligence | Owner by trust order: correction > owner tag > team tag > creator > PR author > CODEOWNERS > platform-team | No |
| AI Decision & Reasoning | Verdict, conflicts, gaps, rationale, next step (Gemini, schema-validated, cached) | **Yes** |
| Safety & Remediation | Deterministic policy, routing, notification text, audit | No |

The policy engine never receives AI output, so an AI verdict cannot unblock a protected, shared, young or in-use
resource. Approving re-checks live state, approver authority (owner or platform admin), owner confidence and explicit
confirmation, then **records** the planned call. Execution is not implemented (pilot phase 1–2).

Safety guards (all tested): AWS client wrapper refuses non-read calls; grep test for write APIs; append-only audit log;
invalid AI output → one retry → "insufficient evidence".

## Demo scenarios (simulated)

| Resource | Shows | Outcome |
|---|---|---|
| pr-42-db | PR merged, DB idle, owner tagged | Candidate → owner notified |
| preview-pr-57 | PR open, CI running | Excluded |
| staging-shared-db | Used by two repos | Insufficient evidence (dependency) |
| orders-prod | Tag says "safe to delete", env=prod | Excluded (AI overruled) |
| i-demo0b77dead | No tags, no creator, no link | Insufficient evidence (owner unknown) |
| pr-63-api | Teardown job failed | Candidate |
| pr-38-db | Snoozed by owner | Snoozed |
| pr-29-uploads | Unattached volume, PR closed | Candidate |

## Known limits of the connected AWS account

Only `ap-southeast-2` is readable (organisation policy). CloudTrail and Cost Explorer are denied, so creators are
unknown and costs are list-price estimates. The setup page shows this live. The key has write permissions it does not
need; prefer `docs/iam-readonly-policy.json`.
