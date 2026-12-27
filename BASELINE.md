# Vortex local safety baseline

2026-12-21 · Spec 00 · local checkout on vortex-upgrade

## Reproduce locally

Use a clean shell, the existing Python 3.12 venv with requirements.txt, Node and PostgreSQL tools. Run from the repository root with ports 55487, 5500 and 8000 free. This creates a new temporary cluster with loopback trust for a single-user development machine. Stop on any startup failure. The empty working directory keeps project .env files out of settings discovery.

```sh
set -e
root="$PWD"
work=$(mktemp -d)
node --test tests/config.test.js
venv/bin/python -m alembic heads
cd "$work"
initdb -D pg -U vortex -A trust
pg_ctl -D pg -l "$work/postgres.log" -o "-h 127.0.0.1 -p 55487 -k $work" start
trap 'pg_ctl -D "$work/pg" stop' EXIT
createdb -h "$work" -p 55487 -U vortex socialmedia_test
export PYTHONPATH="$root" DATABASE_HOSTNAME=127.0.0.1 DATABASE_PORT=55487
export DATABASE_USERNAME=vortex DATABASE_PASSWORD=dummy DATABASE_NAME=socialmedia
export SECRET_KEY=$("$root/venv/bin/python" -c 'import secrets; print(secrets.token_hex(32))')
export ALGORITHM=HS256 ACCESS_TOKEN_EXPIRE_MINUTES=30
export EMAIL_USERNAME=dummy EMAIL_PASSWORD=dummy RESEND_API_KEY=disabled
export FRONTEND_URL=http://127.0.0.1:5500 API_URL=http://127.0.0.1:8000
"$root/venv/bin/python" -m pytest "$root/tests" --collect-only -q
"$root/venv/bin/python" -m pytest "$root/tests" -q
```

For a browser check, continue in that shell. Create only the fresh disposable application database below. This uses current model metadata and does not exercise migration history.

```sh
createdb -h "$work" -p 55487 -U vortex socialmedia
"$root/venv/bin/python" -c 'from app import models, database; database.Base.metadata.create_all(database.engine)'
ALLOW_LOCAL_MEDIA=true "$root/venv/bin/python" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal from the repository root run
`venv/bin/python -m http.server 5500 --directory travelsocial --bind 127.0.0.1`.
Open http://127.0.0.1:5500 in a fresh browser profile. Check Auth, switch cards, register a synthetic account and check that login before verification offers resend. Inspect request destinations without copying headers or query strings. Only the loopback API should receive API calls. Automated tests cover verified login. The disabled mail setting suppresses delivery, so no verification email arrives. External photo and avatar uploads are disabled on local origins. Stop both servers with Ctrl-C and exit the first shell to stop PostgreSQL. The temporary directory remains on disk.

Dev Compose maps port 5433 to postgres:5432 and forces disabled email and local links. The example already listed the required settings. Its database host is for containers. Keep real secrets out of Docker build contexts (the Spec 00 snapshot copied the whole directory. Spec 05 adds a build allowlist). No container build or deployment was run.

## Evidence and compatibility

- Before edits, 31 tests collected. Used a temporary copy of the original suite with only destructive fixture setup replaced by transactional DDL and savepoints. Sandbox denied PostgreSQL shared memory and then loopback access (31 setup errors). Rerun with local access passed 31/31 with 137 warnings in 13.80s.
- Final run on PostgreSQL 17.11 and Python 3.12.0 collected 39 tests and passed all 39 in 14.94s with 67 warnings. Zero pytest schemas remained. The temporary server was stopped.
- Pytest reads explicit process variables for the DB target, accepts localhost or 127.0.0.1 on 5432, 5433 or 55487, pins IPv4 and appends _test to a validated base name. Use only a disposable local cluster. Per-test random schemas, transaction rollback and session savepoints isolate even handler commits. No drop_all. Mail is captured at the Resend SDK boundary. Existing login fixture sets is_verified, shared synthetic users remain unverified for the rejection test. Verification links target local /users/verify-email, resets target the local frontend /reset-password (no reset page in this shell).
- New logins issue type=access. Prior login tokens with exactly user_id and exp remain valid through their signed expiry, subject to the configured algorithm, signature, positive integer database ID and user lookup. No refresh or extension. The example lifetime is 30 minutes. After the last old issuer has stopped and the longest configured lifetime has elapsed, remove the untyped branch in a separately reviewed change. Verification and reset tokens cannot authorize REST. Keep query tokens out of access logs.
- Node v24 checked all ten individual scripts and the combined active declarations. Five config tests passed. Alembic reported 1a5ec1408e23 as the single head. No migrations run.

## Browser inventory for Spec 01

Headless Chrome ran the local shell with fresh profiles, fetch intercepted before scripts, external connections denied and synthetic storage. Checked uncaught errors, console errors, selected views and requested URLs. Responses were left pending. This measures startup and event wiring only.

- Before edits all ten files parsed separately. Both startup states reported `Identifier 'API_URL' has already been declared`. The entire legacy script failed before binding. Auth still opened signed out. Home with a synthetic token attempted /users/me, /posts/feed, /notifications/unread-count and /messages/conversations on the live host. No requests were transmitted.
- After edits Auth opened without requests. Home attempted those four paths on 127.0.0.1:8000 only. No startup errors on 5500. On 5501 both states displayed the expected configuration error without fetch calls. Storage keys token and vortex-theme remain unchanged.
- Legacy script.js remains unloaded for comparison. Besides API_URL and token, conflicting bindings include loginForm, registerForm, logoutButton, createPostForm, userSearchForm, exploreForm, notification controls, conversation state and editProfileForm. Do not wrap and activate it. That would duplicate handlers. Its explicit load-conversations-button and load-my-profile-button controls are absent from the shell. Current scripts auto-load conversations and use profile navigation. No distinct working feature was observed to disappear.
- Current ownership from source inspection includes auth.js for login, resend, registration and logout, posts.js for compression, composer, tags, Explore and carousel, feed.js for Home cards, likes, comments, save and edit/delete, profiles.js for search, follow, profile, avatar and modal, notifications.js for count/list/read, messages.js for REST history/send, saved.js for bookmarks and navigation.js for eight views, mobile controls and theme. Explore waits for submit. Home has no recommendation fallback. A synthetic profile Message click reproduced **two** GETs to /messages/2 via profiles.js and messages.js. Consolidate in Spec 01. No full authenticated browser, upload, mobile or deployment parity claim.

## Remaining exposure

Source inventory counts innerHTML occurrences including clears and static templates. Treat interpolated API data as untrusted.

| Renderer | Count | Review targets |
|---|---:|---|
| feed.js | 6 | post and comment text, names, carousel attributes |
| posts.js | 5 | Explore titles, content and images |
| profiles.js | 10 | search, bio, username, data attributes and image URLs |
| messages.js | 8 | message bodies, previews, names and avatars |
| notifications.js | 3 | actor and avatar markup |
| saved.js | 5 | titles, content and images |
| navigation.js | 1 | static theme labels |
| archived script.js | 23 | duplicated legacy renderers |

Auth errors use textContent. Specs 01–04 require safe rendering checks. Local storage remains readable by injected scripts. Review raw ORM responses without explicit public schemas in Explore, bookmarks, image and tag routes, public user email exposure, inconsistent published filters, and missing post ownership checks on tag attach/removal before release. Review unsigned upload policy and proxy verification-link logging separately. No live resources inspected.
