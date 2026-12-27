# Vortex · owner execution

Run on the Mac from the original project directory. Stop at the first failure. Keep secrets, backup files, prompts and raw terminal history private. Only the sanitized results belong in the release record.

## 1 · Mac — recovery and pgAdmin

Keep an independent SSH session and DigitalOcean recovery access. Use trusted host keys. If the server might have been compromised, stop for incident review and inspect the dump in a protected recovery environment with outbound networking blocked. [PostgreSQL restore warning](https://www.postgresql.org/docs/16/app-pgrestore.html).

Before approving ACCESS, duplicate each **direct remote** pgAdmin registration. Keep its database, DB user and SSL protection. For PostgreSQL on the same Droplet set the duplicate’s Connection host to 127.0.0.1 and port to 5432. In [SSH Tunnel](https://www.pgadmin.org/docs/pgadmin4/latest/server_dialog.html) enable tunneling through the verified Droplet SSH host on port 22 with your existing SSH login. If certificate verification needs a hostname, preserve that verification and resolve it privately before continuing. Keep development on its existing host and port if local or separate. Test both profiles in fresh connections with `SELECT 1;`. Keep the former registrations, disconnect direct sessions and account for backup jobs, replicas and every other direct client. Do not close access if either test fails.

## 2 · Mac — one interactive command through the credential gate

```bash
cd '/Users/edisaviles/Desktop/personal projects/socialMediaServer' &&
bash release-kit/owner.sh
```

Enter the trusted root alias or root@host only, then authenticate privately. SAFE confirms a trusted source and protected, encrypted, non-synced home volume. The helper validates the existing backup-islm5s6s on Ubuntu, copies it only if absent, restores in a private socket-only Mac cluster and compares all 11 application tables against one current read-only snapshot. It leaves the off-host copy and stopped drill under ~/VortexRecovery. The comparison covers rows, schema revision and constraints. It does not replace a role, media or infrastructure backup. An age or data mismatch requires checking recovery coverage before cutover. Never restore over production. No new dump runs automatically.

Until ACCESS the helper only reads server state. Require the final recovery PASS, correct schema, healthy services and verified pgAdmin access. ACCESS installs checksum-verified scripts in /root/vortex-release/kit-07 without overwriting the existing kit or backup. PROTECT confirms access to the service-owned environment file at mode 0600. CLOSE 5432 removes only the exact public rule. Do not approve any unreviewed removal. Reconnect both pgAdmin profiles and confirm 5432 and 8000 are restricted at both firewalls, including IPv6. If needed, use the existing SSH connection to repair the tunnel or allow only a verified client source. Never reopen unrestricted access.

Read section 3 before confirming ROLE. Press Enter at ACCESS or ROLE to stop safely. To retry just the Mac recovery check run `bash release-kit/recover.sh`. If the backup is too old or mismatched, reconcile changes with available recovery coverage. Only if truly needed, an owner may run `cd /root/vortex-release/kit-07 && python3 -I -B server.py backup` on Ubuntu (use /root/vortex-release before kit installation), then `bash release-kit/owner.sh backup-NEWID` on the Mac to run the same checks with that exact replacement ID. If the runtime role has already been prepared, use `bash release-kit/recover.sh backup-NEWID` for recovery checks alone. Do not proceed on partial success.

## 3 · Owner credential gate

Treat the historical signing key and shared database password as exposed. The patched cloud-init installation does not establish whether the old administrator password was reused. With independently tested SSH keys and recovery, use `passwd` at the Ubuntu root prompt to replace an affected root password and `passwd edis` only if that separate account actually uses an affected password. Verify a fresh independent login before closing either session. Retire obsolete GitHub deployment credentials after checking consumers. Review access logs privately. If active compromise is suspected, contain the incident first.

Obtain a new Resend sending-only key for the verified domain. Review Cloudinary preset restrictions and replace affected private keys in their actual consumers. Preserve the existing browser cloud and preset. Confirm legacy email settings are unused outside Resend. Store credentials in your protected manager.

**ROLE in the helper or Ubuntu root for manual resumption only.** Choose a random 32+ character URL-safe database password. Supply it only at hidden prompts. Select the actual canonical frontend. Confirm private grants are appropriate for this dedicated application database. The helper invokes the following once. Do not repeat after success.

```bash
cd /root/vortex-release/kit-07 && python3 -I -B server.py role
```

This creates a separate nonadministrative login with DML on 11 application tables and use of their sequences. It refuses inherited public-schema CREATE. It prepares root-only `/etc/vortex/api.env` with a new signing key, the new DB and Resend credentials, production URLs and local media disabled. No running service switches yet. If the role exists with no password after an interruption, investigate and use `python3 -I -B server.py resume-role`. For a completed role and absent candidate file use `finish-env`. Do not rerun role creation or overwrite settings. Keep the old DB login working for the existing service until backend cutover. For suspected active misuse restrict traffic and coordinate immediate revocation.

## 4 · Mac and GitHub — owner integration and CI

Use the prepared review worktree. Only if absent, run `bash release-kit/prepare.sh` once from the original checkout. It requires the reviewed remote refs and combines main’s introduction with the detailed upgrade README. The isolated release branch holds the resolved merge. The owner commits and pushes from that worktree. Do not include unreviewed changes. Confirm legacy automation stays disabled, old credentials and hooks cannot deploy, and review the staged file list before publishing.

```bash
(
  set -eu
  cd "$HOME/vortex-review-07"
  [[ $(git branch --show-current) == release/vortex-07 ]]
  [[ $(git rev-parse MERGE_HEAD) == 8889c9e378107ec6a20be7c306cc5b70bc03aaeb ]]
  [[ $(git ls-remote origin refs/heads/main 2>/dev/null | cut -f1) == "$(git rev-parse MERGE_HEAD)" ]]
  git diff --cached --check
  git diff --quiet
  git diff --cached --quiet HEAD -- app alembic travelsocial
  git commit -m 'Prepare approved Vortex release and isolate test-only CI'
  git push -u origin release/vortex-07
)
```

[Open the PR into main](https://github.com/EdisXT/socialmediaserver/compare/main...release/vortex-07?expand=1). Keep the old workflow disabled. Require **Vortex checks / verify** on the exact candidate and verify its commands, no production environment or secrets, no privileged runner and no auto-deploy. If the renamed workflow inherits a disabled state, do not re-enable the old default-branch code. Resolve with the administrator using an isolated checks-only workflow first. After explicit owner review, merge via GitHub personally and wait for the same checks on main. Keep branch review protections. CI runs automatically. CD is the manual, checksum-verified, SHA-gated operation below. Do not restore SSH credentials to Actions.

**Mac, Zsh.** Run from the original checkout. Use the full green main SHA from GitHub. The package must match the reviewed tree, including after a squash merge. Keep the same terminal variables.

```zsh
cd '/Users/edisaviles/Desktop/personal projects/socialMediaServer' &&
read -rs 'DEST?Trusted root SSH destination: ' && printf '\n' &&
[[ "$DEST" =~ '^[a-zA-Z0-9][a-zA-Z0-9_@.:-]*$' ]] &&
read 'SHA?Green main SHA: ' &&
git fetch -q origin main 2>/dev/null &&
bash release-kit/package.sh "$SHA" &&
scp -qr -o StrictHostKeyChecking=yes "$HOME/vortex-package-$SHA" "${DEST}:/root/vortex-release/"
```

Do not proceed on a checksum or tree mismatch. Reconcile the changed revision through review. The printed SHA256 is a public artifact checksum.

## 5 · Ubuntu root — stage the exact candidate before switching traffic

Obtain staging approval. Rehearse on isolated infrastructure if available. No staging environment has been verified. Obtain an explicit owner decision on this gap. A mismatched schema or unreviewed migration stops this procedure.

```bash
cd /root/vortex-release/kit-07 &&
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
cd /root/vortex-release/kit-07 &&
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

**Frontend second.** SECURED requires retiring affected privileged credentials, reconnecting both pgAdmin profiles with updated credentials where applicable, and confirming restricted ingress. FRONTEND switches static files. OPEN releases maintenance.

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

With owner approval, if the frontend was switched, run `bash switch.sh static-rollback "$SHA"`. This returns the symlink to the preserved tree under maintenance. For a backend failure use `bash switch.sh isolate "$SHA"` after approval to stop the failed unit and close existing sockets. The previous API used superuser credentials and lacked draft protections. Keep it offline. If a corrected configuration resolves the problem, run `bash switch.sh retry-backend "$SHA"` under maintenance with the previous static root and unchanged reviewed override. Only after a successful static rollback, private compatibility testing with the secured backend and explicit owner rollback approval, `bash switch.sh open-previous "$SHA"` can serve the retained frontend. Otherwise stay in maintenance. Recover using an owner-reviewed compatible build and the new restricted credentials. Do not blindly restore the old service, old keys, or database. For a failed proxy edit use the private Nginx copy to restore only the affected vhost, retain a maintenance barrier and rerun syntax checks before any approved reload. If the origin cannot enforce maintenance, restrict traffic at the edge and origin first. Preserve post-cutover writes. Data recovery requires a separate authorized target and reconciliation.
