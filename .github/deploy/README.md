# Deploying Vortex

Finish the staged, owner-controlled cutover and verify the live site **before merging** this workflow. The existing installer requires an active secured backend. A staged directory alone is insufficient. Keep `build-deploy.yml` disabled. Do not rerun it.

Both workflows share the `vortex-production` concurrency group and the exclusive server lock `/run/vortex-deploy.lock`. Hold that same lock for the initial cutover through public verification. Disabling the old workflow leaves queued runs in place. Once main advances, their original commit fails the current-main check before SSH.

The job uses the existing GitHub environment `testing` and `PROD_HOST`, `PROD_USERNAME`, and `PROD_PASSWORD`. Keep its approval and branch protections. The SSH account must be root or able to use sudo with the existing password. The runner checks the server against the public Ed25519 key previously trusted by the owner, stored under a host alias. Investigate any mismatch through the provider console.

- Automatic runs require a successful **Vortex checks** push on the current main SHA. Pull request runs cannot deploy.
- For a manual run select **Actions → Deploy production → Run workflow → main**. If disabled, confirm the path is `deploy-production.yml` before enabling it. Manual runs also require a successful main push for the same SHA.
- Verify the API health, login, posts, images and live messages after deployment. A successful file transfer alone cannot verify user flows.

## Existing server requirements

This job updates an already secured installation. It does not provision the initial upgrade. It recognizes the systemd checkout at `/home/edis/app/src` with `/var/www/travelsocial`, or the active release-kit service directory and matching `/var/www/vortex-current` target. It updates those paths in place, so use the Actions run SHA to identify the installed code. Directory names alone no longer identify the running revision.

The service must already use the protected production environment, restricted `vortex_runtime` role, live settings, local media disabled, loopback Gunicorn with VortexWorker, and the existing PostgreSQL schema. The Nginx WebSocket route must already be configured. Dependency and migration changes require owner review outside this job. No package installation, database writes, environment edits, Nginx reload or service configuration changes are performed by the installer.

The deployer replaces named application files, restarts only `api`, checks HTTP 200 and anonymous 401 and waits for four database listeners. It then updates frontend assets with entry pages last. On a caught failure it restores changed files and restarts the previous API if needed. An interrupted process or failed rollback needs owner recovery. Disable deployments during recovery. For a code regression revert the offending change through a reviewed PR and let the corrected main SHA pass checks. Do not restore old credentials or overwrite the database.
