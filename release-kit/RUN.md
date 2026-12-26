# Vortex · owner execution

Run one block at a time. **Stop at the first error.** Use Terminal on the Mac and a separate trusted root SSH session on Ubuntu. Nothing auto-deploys. Keep authentication prompts private. Never enable shell tracing. Keep this kit outside the application artifact.

## 1 · Mac — first command, read only

```sh
cd '/Users/edisaviles/Desktop/personal projects/socialMediaServer' &&
bash release-kit/preflight.sh
```

Use the existing root SSH destination or trusted root alias. This checks remote refs without fetching, public HTTPS and filtered live state. Expect both refs to match, TLS 0, active units, PostgreSQL 16, matching schema, and a final `VORTEX: end`. A changed Git ref blocks integration, not urgent containment. For password-only SSH use the existing verified host key. Never override a host-key warning.

**Recovery gate.** Keep the first connection open. Confirm a second independent SSH login and working DigitalOcean recovery access before making changes. In GitHub verify the legacy workflow remains disabled, no pending deploy and no other deployment hook. Check the DigitalOcean firewall for both IP families. Account for remote DB clients, replication, administration and scheduled backups, even if the session count is zero. If nonlocal clients exist, preserve them with tested source-specific access before removing public rules. Never paste raw rules, credentials or terminal history.

## 2 · Mac → server — owner authorizes containment and backup

Use this only after checking the report. The following assumes the kit directory was absent. If present, inspect the earlier attempt privately instead of overwriting it.

```zsh
read -rs 'DEST?Trusted root SSH destination: ' && printf '\n' &&
[[ "$DEST" =~ '^[a-zA-Z0-9][a-zA-Z0-9_@.:-]*$' ]] &&
ssh -o StrictHostKeyChecking=yes "$DEST" 'test "$(id -u)" = 0 && mkdir -m 700 /root/vortex-release' &&
scp -q -o StrictHostKeyChecking=yes release-kit/{server.py,switch.sh} "${DEST}:/root/vortex-release/"
```

**Ubuntu root.** The first command restricts the verified service-owned file to 0600 after confirmation. It offers to remove only exact broad 5432 and 8000 UFW rules, leaving SSH and scoped rules alone. It refuses active external DB sessions. Do not approve a removal if another consumer might lose access. If required, add a private allow rule for that client and test a new connection first. Confirm the provider firewall independently. If a known client loses access restore just its approved source rule, never blanket access.

```bash
cd /root/vortex-release &&
python3 -I -B server.py contain &&
python3 -I -B server.py inventory
```

Expect 0600 and no exact broad rules. Check unexpected ranges or generic allow rules separately. Take the backup even if a firewall change is deferred. Run the following as root on protected storage.

```bash
cd /root/vortex-release && python3 -I -B server.py backup
```

Record the printed `backup-…` ID. The script requires the reviewed Alembic head. On drift, stop the release and have the DBA take a separate protected backup. Never stamp or migrate automatically.

**Mac.** Keep the same Mac terminal for the SSH destination. Use an approved encrypted volume on an isolated recovery machine, with matching PostgreSQL tools 16 or later. Keep the backup outside Git and sync folders. The example uses your home volume only if encrypted and approved. Review the dump source for trust first. The drill runs SQL as your local account. If compromise is suspected use an isolated recovery VM with outbound access blocked.

```zsh
(
  set -eu
  umask 077
  read 'B?Backup directory ID: '
  [[ "$B" =~ '^backup-[A-Za-z0-9_-]+$' ]]
  D="$HOME/VortexRecovery/$B"
  mkdir -p "$HOME/VortexRecovery"
  mkdir -m 700 "$D"
  scp -q -o StrictHostKeyChecking=yes "${DEST}:/root/vortex-release/$B/*" "$D/"
  bash release-kit/drill.sh "$D"
)
```

Require PASS for checksums, a fresh offline restore, head, 11 counts and constraints. The drill stops only its own isolated cluster. Preserve the protected backup off-host and secure the restored directory. Roles are inventoried without passwords. Ownership, role mappings and media recovery require separate validation. Compare sequences, a historical post with attachments, unread history and notification totals privately before confirming recovery. Never restore on top of production.

## 3 · Owner credential gate

Treat the historical signing key and shared database password as exposed. The patched cloud-init installation does not establish whether the old administrator password was reused. With independently tested SSH keys and recovery, use `passwd` at the Ubuntu root prompt to replace an affected root password and `passwd edis` only if that separate account actually uses an affected password. Verify a fresh independent login before closing either session. Retire obsolete GitHub deployment credentials after checking consumers. Review access logs privately. If active compromise is suspected, contain the incident first.

Obtain a new Resend sending-only key for the verified domain. Review Cloudinary preset restrictions and replace affected private keys in their actual consumers. Preserve the existing browser cloud and preset. Confirm legacy email settings are unused outside Resend. Store credentials in your protected manager.

**Ubuntu root.** Choose a random 32+ character URL-safe database password. Supply it only at hidden prompts. Select the actual canonical frontend. Confirm private grants are appropriate for this dedicated application database.

```bash
cd /root/vortex-release && python3 -I -B server.py role
```

This creates a separate nonadministrative login with DML on 11 application tables and use of their sequences. It refuses inherited public-schema CREATE. It prepares root-only `/etc/vortex/api.env` with a new signing key, the new DB and Resend credentials, production URLs and local media disabled. No running service switches yet. If the role exists with no password after an interruption, investigate and use `python3 -I -B server.py resume-role`. For a completed role and absent candidate file use `finish-env`. Do not rerun role creation or overwrite settings. Keep the old DB login working for the existing service until backend cutover. For suspected active misuse restrict traffic and coordinate immediate revocation.

## 4 · Mac and GitHub — owner integration and CI

Only after reviewing incoming main and approving a local integration merge. The script requires the reviewed refs. It creates a separate worktree, starts a no-commit merge there, resolves only README using the detailed local version, carries over the three release documents and checks the renamed test-only workflow. It never commits or touches main. The original checkout and local kit stay intact.

```sh
bash release-kit/prepare.sh
```

On unexpected conflict stop. If abandoning an in-progress merge use `git -C "$HOME/vortex-review-05" merge --abort` only in that newly created integration worktree. Inspect the incoming summary and staged changes privately. Retain any desired wording and stage only reviewed paths. When you approve, personally run:

```sh
cd "$HOME/vortex-review-05" &&
git diff --cached --check &&
git commit -m 'Integrate approved Vortex upgrade and isolate verification workflow' &&
git push -u origin release/vortex-05
```

Open the PR into main. Keep the old workflow disabled. Require **Vortex checks / verify** on the exact candidate and verify its commands, no production environment or secrets, no privileged runner and no auto-deploy. If the renamed workflow inherits a disabled state, do not re-enable the old default-branch code. Resolve with the administrator using an isolated checks-only workflow first. After explicit owner review, merge via GitHub personally and wait for the same checks on main. Keep branch review protections. CI runs automatically. CD is the manual, checksum-verified, SHA-gated operation below. Do not restore SSH credentials to Actions.

**Mac, Zsh.** Use the full green main SHA from GitHub. The package must match the reviewed tree, including after a squash merge. Keep the same terminal variables.

```zsh
cd '/Users/edisaviles/Desktop/personal projects/socialMediaServer' &&
read 'SHA?Green main SHA: ' &&
git fetch origin main &&
bash release-kit/package.sh "$SHA" &&
scp -qr -o StrictHostKeyChecking=yes "$HOME/vortex-package-$SHA" "${DEST}:/root/vortex-release/"
```

Do not proceed on a checksum or tree mismatch. Reconcile the changed revision through review. The printed SHA256 is a public artifact checksum.

## 5 · Ubuntu root — stage the exact candidate before switching traffic

Obtain staging approval. Rehearse on isolated infrastructure if available. No staging environment has been verified. Obtain an explicit owner decision on this gap. A mismatched schema or unreviewed migration stops this procedure.

```bash
cd /root/vortex-release &&
read -r -p 'Green main SHA: ' SHA &&
bash switch.sh stage "$SHA"
```

This builds a separate Python 3.12 venv with the existing Gunicorn version, checks the candidate and prepares a new static directory, systemd override and Nginx snippets. It saves a private Nginx copy under `state-$SHA/nginx`. No service restart yet. On failure leave the old release in place and inspect the failed step privately. No destructive cleanup.

**Nginx.** Privately identify the actual enabled TLS vhosts. Never paste a full config. In the existing HTTPS API server replace its previous proxy locations with the lines below. Preserve certificates, redirects and unrelated protections. Ensure `/etc/nginx/conf.d/*.conf` is included once at HTTP scope before the vhosts. Configure trusted Cloudflare real-IP sources only from verified current edge networks if proxied. Prevent direct origin bypass. Do not trust arbitrary incoming forwarding headers.

```nginx
if (-f /etc/nginx/vortex-maintenance) { return 503 "Vortex maintenance"; }
include /etc/nginx/snippets/vortex-proxy.conf;
```

In each serving frontend TLS server replace the root and relevant locations with the following, keeping redirect-only hosts separate. Remove conflicting access logs and preserve security headers where Nginx inheritance would otherwise drop them. Ensure cache rules respect version arguments. Bypass edge caching for API, maintenance and reset responses.

```nginx
if (-f /etc/nginx/vortex-maintenance) { return 503 "Vortex maintenance"; }
access_log /var/log/nginx/access.log vortex_api;
root $vortex_root;
index index.html;
location / { try_files $uri $uri/ =404; }
location ^~ /reset-password/ {
    add_header Cache-Control "no-store" always;
    add_header Referrer-Policy "no-referrer" always;
    try_files $uri $uri/ =404;
}
```

Use a private editor only on the verified vhost files. The example prompts for one absolute file path at a time. Repeat for a separate frontend file. No automatic vhost replacement.

```bash
read -r -p 'Existing vhost absolute path: ' VHOST
[[ $VHOST == /etc/nginx/* && -f $VHOST ]] && nano "$(realpath "$VHOST")"
```

## 6 · Ubuntu root — explicit release approval required here

Confirm emergency access, a verified current backup and incident response status. Confirm Cloudflare Full (strict), WebSockets and provider settings. Plan for new login sessions and replacement email links. Schedule the pending OS reboot separately. Do not combine it with cutover. If needed, refresh the backup and repeat the drill. Do not proceed on stale recovery evidence.

```bash
cd /root/vortex-release &&
bash switch.sh hold "$SHA" &&
bash switch.sh proxy "$SHA"
```

Only enter serving frontend hosts, excluding redirect-only aliases. Require Nginx syntax success and the exact maintenance response on API and each serving frontend. The marker is effective only after the snippets load. Check external maintenance privately and ensure port 8000 cannot bypass it.

**Backend first.** Only after explicit owner authorization enter the requested DEPLOY confirmation.

```bash
bash switch.sh backend "$SHA"
```

Require root HTTP 200, anonymous posts 401, reviewed working directory, loopback-only upstream and four PostgreSQL listeners under the new login. Keep maintenance active. Confirm the old app pool is drained. Now rotate any affected former DB login and bootstrap administrator once per distinct identity after accounting for every other consumer. For the local postgres administrator use the private interactive command below. For another affected role use the DBA’s verified role name with the same password prompt. Never change a role based on an assumption.

```bash
(cd / && runuser -u postgres -- psql -Xw -h /var/run/postgresql -p 5432 -d postgres -c '\password postgres')
```

Confirm fresh access and retire unused old login privileges with DBA approval. Do not revoke table ownership or impair recovery. Never edit a Compose password to change this running database.

**Frontend second.** Each command requests a separate confirmation.

```bash
bash switch.sh frontend "$SHA" &&
bash switch.sh open "$SHA"
```

## 7 · Mac — canary and fallback

```sh
bash release-kit/verify.sh "$SHA"
```

Use controlled accounts and test media only. Verify registration → Resend verification → login → password reset → old password and used link rejected → new login. Publish two test photos through Cloudinary. Verify Home, Explore, Saved, Profile, carousel and hidden drafts. Test A↔B live messages without refresh, C excluded, reconnect and independent unread totals. Confirm WSS 101 and no query token. Do not capture auth frames. Revoke superseded provider credentials once the replacement works. Record results without private data.

**Ubuntu root, on failure.** Confirm emergency containment first. Do not reopen after a failed security check.

```bash
bash switch.sh hold "$SHA"
```

With owner approval, if the frontend was switched, run `bash switch.sh static-rollback "$SHA"`. This returns the symlink to the preserved tree under maintenance. For a backend failure use `bash switch.sh isolate "$SHA"` after approval to stop the failed unit and close existing sockets. The previous API used superuser credentials and lacked draft protections. Keep it offline. Recover using an owner-reviewed compatible build and the new restricted credentials. Do not blindly restore the old service, old keys, or database. For a failed proxy edit use the private Nginx copy to restore only the affected vhost, retain a maintenance barrier and rerun syntax checks before any approved reload. If the origin cannot enforce maintenance, restrict traffic at the edge and origin first. Preserve post-cutover writes. Data recovery requires a separate authorized target and reconciliation.
