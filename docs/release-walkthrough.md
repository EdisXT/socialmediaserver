# Vortex · Owner-controlled release walkthrough

**Implementation accepted. Production release blocked.** This guide records instructions for Edis. No remote action has been taken. Stop at each approval gate. The release decision is separate from implementation acceptance.

## Stage 1 · Assess exposure and contain the legacy workflow

**Scope** — Your Mac and the GitHub website only. Keep pushes, merges, deployment runs and credential changes on hold. Do not SSH into the server. Do not share command output containing secrets. The checks below print only file names, revision IDs and status.

### 1. Identify the affected files on your Mac

In Terminal run these commands individually. If changing directories fails, stop.

```sh
cd '/Users/edisaviles/Desktop/personal projects/socialMediaServer'
git branch --show-current
git rev-parse --short HEAD
git status --short
git grep -l -E '^[[:space:]-]*(SECRET_KEY|DATABASE_PASSWORD|POSTGRES_PASSWORD)[=:][[:space:]]*[[:alnum:]]' db6e62d9 cff2e2cc -- docker-compose.yml docker-compose-dev.yml
```

**Expected** — The branch is `vortex-upgrade`. The reviewed local tip was `e0c7b63`. Status may list this documentation update. The last command prints only these two locations.

```text
db6e62d9:docker-compose.yml
cff2e2cc:docker-compose-dev.yml
```

**If different** — A different tip or missing object means this evidence needs reconciliation. Check your checkout location and branch. Preserve all changes. Do not reset, switch branches, fetch or display the historical files. Keep the exposure finding open even if the search returns nothing. The filename-only check locates two examples from the [original offline audit](owner-verification.md#1-local-credential-and-ci-findings).

### 2. Classify potential reuse privately on your Mac

**No terminal command.** A local Git search cannot establish which secrets a server uses. Consult existing private provisioning and password-manager records by date, environment, owner and version ID. Avoid revealing values or using a clipboard comparison.

| Item | What to establish |
|---|---|
| JWT signing key | Was each environment independently provisioned with a different key or replaced after exposure? Include every REST and WebSocket worker. |
| Shared database password | Check the application role and PostgreSQL bootstrap role separately. Include migration tools, backup jobs and old Compose volumes. |
| Original archive | Identify recipients, copies and old image builds that may have included the environment file. Assess mail, provider and deployment credentials separately. |

**Expected** — Record each item as **independent**, **replaced and revoked**, **reused** or **unknown**, with a private reference to the evidence. The original audit found the signing key and shared password in 32 of the 53 commits examined at that time. The later local tip is a separate snapshot.

**If uncertain** — Mark it unknown and treat it as exposed. Keep release blocked. If reuse is confirmed or compromise appears active, escalate immediately to the owner responsible for incident response. Do not test historical credentials, inspect live settings, rewrite Git history or rotate anything at this stage. Continue containment of the automatic workflow.

### 3. Identify the legacy workflow on your Mac

```sh
git rev-parse --short origin/main
git grep -l -E 'ssh-action|rsync|git reset' origin/main HEAD -- .github/workflows/build-deploy.yml
git diff --quiet HEAD -- .github/workflows && echo "Workflow files unchanged"
```

**Expected** — At review time the cached main revision was `3854b7c`. The search printed only `origin/main:.github/workflows/build-deploy.yml`. The final line read `Workflow files unchanged`. These commands use local references. The local candidate has a checks-only workflow named **Vortex checks**. The older workflow named **Build and Deploy Code** could replace server files, delete static files during sync and restart services on a main push.

**If different** — If HEAD matches, the workflow has local changes or there is no cached main, pause any release work. Use the next step to verify the hosted workflow identity. Never infer hosted state from a local reference.

### 4. Disable the legacy workflow on GitHub

This is an **owner-only GitHub setting change**. Perform it only when you authorize containment. No terminal command is needed. GitHub CLI was unavailable in the local shell.

1. Sign in privately and select the repository **EdisXT/socialMediaServer**. Verify the owner, repository and default branch. Open **Actions**.
2. Find **Build and Deploy Code** in the left sidebar. Confirm its file is `.github/workflows/build-deploy.yml` on the default branch. Use workflow metadata only. Avoid raw logs, environment dumps and old diffs.
3. If it is the legacy workflow, select the **…** menu at the top right of the workflow page, then **Disable workflow**. Do not choose Run or Re-run. Record the time and refresh.
4. If the page already says disabled, leave it disabled. If only **Vortex checks** appears, verify the default-branch revision and workflow identity before changing anything. The two versions share a path. A name change alone does not prove that deployments are gone.

**Expected** — GitHub reports the workflow disabled and offers **Enable workflow**. Leave it disabled. This setting can also prevent checks on the replacement workflow at the same path. Before relying on PR checks, separately review how to run checks without restoring the main-push deployment path.

**If unavailable** — A missing menu may indicate insufficient permissions or a different workflow. Ask a repository administrator to verify and disable the exact legacy workflow. Do not disable unrelated workflows or enable a workflow to test it. See [GitHub’s workflow controls](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows).

### 5. Check pending work and alternate triggers on GitHub

**No terminal command.** In **Actions → All workflows**, inspect queued, waiting and in-progress runs, including runs from older revisions. Do not approve a pending deployment. For a confirmed legacy run that is still queued and has not started, the owner can open it and select **Cancel workflow**. Refresh until cancellation is confirmed.

If deployment may already have begun, pause the release and contact the operator immediately. Cancellation cannot undo a partial file sync or restart. Record only the run ID, time and status. Do not retry, restart or roll back blindly. See [GitHub’s cancellation procedure](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/cancel-a-workflow).

Review **Settings → Webhooks**, **Deploy keys**, **Environments**, **Actions → Runners** and **Secrets and variables → Actions** by name and scope only. Check for any other main-push integrations and access available to old runs. Do not reveal webhook URLs, secret values or key material.

**Expected** — No pending or active deployment, the legacy workflow remains disabled after refresh, and any alternate deployment paths are identified. If controls are hidden, a job is still active, or alternate automation remains possible, record the unresolved item and keep the release blocked.

### Stop for owner approval

Report only the classifications for JWT, database and archive exposure, workflow state, pending-run status and alternate-trigger status. No screenshots, values, links containing tokens or raw logs. Approval of the next stage does not authorize credential changes, deployment or production access.

## Later gates · Await separate approval for each

| Stage | Owner decision and evidence |
|---|---|
| 2 · Credential response | Decide which secrets need replacement, who owns each change and how to preserve access. Use the [response plan](owner-verification.md#2-credential-response-and-rotation). Execution requires separate permission. |
| 3 · Infrastructure inventory | Confirm the actual DigitalOcean host, systemd versus Compose, TLS vhosts, Cloudflare, PostgreSQL identity, permissions and staging isolation. Obtain explicit permission before any server access. |
| 4 · Backup and recovery | Confirm encrypted destination, source profile, independent empty recovery host and successful [restore drill](owner-verification.md#4-database-backup-and-recovery-drill). |
| 5 · Staging and CI | Verify safe PR checks, retained assets, recovery links, four listeners, database capacity, WSS, Cloudinary and Resend with approved test identities. |
| 6 · Release decision | Review the exact artifact, maintenance window, rollback authority and [deployment order](release-readiness.md#deployment-order). No release without explicit approval. |
| 7 · Validation or recovery | Record owner smoke results and decide whether to continue or invoke the [rollback procedure](release-readiness.md#rollback). |

The repository templates indicate an Ubuntu API service under `/home/edis/app/src`, a separate venv, four Gunicorn workers behind Nginx on loopback port 8000, and a static site historically under `/var/www/travelsocial`. The intended domains are `emberlylife.net` and `api.emberlylife.net`. These are planning assumptions. Later command sequences depend on the verified topology and will be reviewed one stage at a time.
