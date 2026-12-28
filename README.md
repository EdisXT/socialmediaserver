# Vortex

**Spec 05 implementation accepted · Production release blocked.** Start with the [owner walkthrough](docs/release-walkthrough.md). See the [release checklist, test evidence and rollback procedure](docs/release-readiness.md). **Historical credentials require owner review before release.** See the [audit and step-by-step owner procedures](docs/owner-verification.md).

Vortex is a full-stack social media application I designed, developed, and deployed using Python, FastAPI, PostgreSQL, JavaScript, HTML, and CSS. The platform allows users to create profiles, share posts, upload images, follow other users, like and comment on content, bookmark posts, exchange messages, and receive notifications.

The backend features RESTful APIs, JWT authentication, OAuth2, password hashing, email verification, and database management using SQLAlchemy and Alembic. I implemented automated testing with pytest, Docker for containerized development, and GitHub Actions for CI/CD.

The application is deployed on a Linux server using Nginx, Gunicorn, Uvicorn, and Cloudflare with HTTPS. This project strengthened my experience in full-stack development, database design, API security, automated testing, and production deployment.

## Live Application

Website: https://emberlylife.net

API: https://api.emberlylife.net

## Features

### Authentication and Users

Users can create accounts, authenticate, and manage their profiles.

Authentication features include:

* User registration
* User login
* JWT authentication
* OAuth2 password flow
* Password hashing
* Email verification
* Password reset
* User profiles
* Usernames
* Profile pictures
* User bios
* Home country information

### Posts

Share a title and story, with optional photos, trip type and comma-separated tags.

* Preview multiple photos, cycle through them, remove one or clear all before sharing.
* Publish text-only trips, edit the title and story, or delete your own posts.
* Search titles, stories, trip types and tags, including hashtags such as `#hike`.
* Sort by newest, oldest or most liked. The API also supports pagination and filtering by author and trip type.

Local Chrome previews with synthetic content and the existing local photo are available for [desktop](docs/spec-02/create-desktop.png), [photo preview](docs/spec-02/create-preview.png), [mobile](docs/spec-02/create-mobile.png) and [Explore](docs/spec-02/explore-mobile.png).

### Social Features

Vortex includes several features that allow users to interact with other travelers and their content.

Users can:

* Like and unlike posts
* Comment on posts
* Bookmark posts
* Follow and unfollow users
* See your own and followed posts first, with recommendations when Home is sparse
* Explore travel posts
* Exchange live direct messages across devices
* View conversation history
* Receive notifications
* Track unread notifications

## Tech Stack

### Backend

Python  
FastAPI  
SQLAlchemy  
Pydantic  
PostgreSQL  
Alembic  
JWT authentication  
OAuth2

### Frontend

HTML  
CSS  
JavaScript

### Testing

pytest  
FastAPI TestClient  
PostgreSQL test database

### Deployment and Infrastructure

Docker  
Docker Compose  
GitHub Actions  
Nginx  
Gunicorn  
Uvicorn  
DigitalOcean  
Cloudflare  
HTTPS

## Architecture

The application is divided into frontend, API, database, and infrastructure layers.

```text
User Browser
     |
     v
Cloudflare
     |
     v
Nginx
     |
     +---------------------+
     |                     |
     v                     v
Static Frontend        FastAPI API
HTML/CSS/JavaScript         |
                            v
                       SQLAlchemy
                            |
                            v
                       PostgreSQL
```

The frontend communicates with the FastAPI backend through REST API requests. FastAPI handles application logic, authentication, authorization, validation, and database operations.

SQLAlchemy provides the ORM layer between the application and PostgreSQL. Alembic manages database schema migrations.

The intended production path is Cloudflare → HTTPS Nginx → four ASGI workers → PostgreSQL. The static site and API have separate hosts. The live topology needs owner verification.

## Database

Vortex uses PostgreSQL as its relational database and SQLAlchemy for database access.

The main entities include:

* Users
* Posts
* Post Images
* Likes
* Comments
* Bookmarks
* Follows
* Tags
* Post Tags
* Messages
* Notifications

Foreign keys and relationships connect users with posts and other social interactions.

For example, users can own posts, follow other users, like posts, save posts, comment on posts, exchange messages, and receive notifications.

Database schema changes are managed with Alembic migrations so changes can be versioned and applied consistently across development and production environments.

## API

The backend is implemented as a REST API using FastAPI.

Major API areas include:

```text
/auth
/users
/posts
/likes
/comments
/bookmarks
/tags
/notifications
/messages
```

The API handles request validation using Pydantic schemas and communicates with PostgreSQL through SQLAlchemy.

FastAPI also provides interactive API documentation while the application is running.

### Live direct messaging

Send messages over REST and receive private change events over one authenticated WebSocket per tab. Each worker listens to PostgreSQL for committed changes. A reconnect restores the inbox and open conversation from stored history. See [architecture, local tests, manual verification and deployment gates](docs/live-messaging.md).

### Home and Explore

Home loads `GET /posts/feed` first. It includes your own posts (including unpublished ones) and published posts from people you follow, newest first with descending ID as the tie-break. With fewer than ten posts on the first page, Home requests `GET /posts/recommended`. This separate section shows published posts by other authors you do not follow. There are no automatic follows or generated posts.

Recommendations put posts from the past 30 days (UTC) ahead of older posts. Within each group they sort by likes, creation time and ID, all descending. Both authenticated feeds return lists of `PostOut` with public author data, tags, images, vote and comment counts, and viewer flags. Both accept `limit` (default 10, range 1–50) and `skip` (default 0, minimum 0). Out-of-range values now return 422 on the existing feed too.

Each section has its own offset and retry. Ranking may change between requests as votes, posts or the UTC cutoff change. The UI suppresses duplicate IDs. Reopen Home to reset both pages and see changes. Following or unfollowing refreshes Home automatically when visible.

Explore loads the newest results once on first open. Submit the form to search, change sort order or refresh results. Both `GET /posts/` (including profile and search results) and `GET /posts/explore` use the same publication rule as Home and include the viewer’s own unpublished posts. The separate Explore endpoint now returns the full typed wrapper.

The API checks publication or post ownership on detail, image, comment, tag, bookmark and post-linked notification reads. Someone else's draft returns 404 and disappears from lists, search and unread totals. Publishing it again exposes the existing interactions to authorized accounts. A post row lock serializes interactions with owner changes. Only the owner edits a post, attaches or removes tags and changes photos. Only the author edits or removes a comment on an accessible post. Each viewer controls their own likes and bookmarks. See the [manual access checks](docs/release-readiness.md#manual-verification).

### Post API compatibility

`POST /posts/` and owner-only `PUT /posts/{id}` require `title` and `content`. Optional write fields are `trip_type`, `image_url` and `published`. Publication defaults to true on creation. On edit, omitted optional values stay unchanged, including an existing false publication flag. The composer keeps the existing image and tag attachment endpoints. An edit leaves the ID, creation time, owner, attached images and tags intact.

During this release, `country`, `city`, `start_date` and `end_date` remain deprecated response fields for older readers. The API ignores these keys in both write bodies and list query strings, including null values and invalid dates. New posts leave those nullable columns empty. Existing values stay stored. The separate profile field `home_country` remains editable.

`GET /posts/` accepts `search`, `trip_type`, `user_id`, `sort`, `limit` and `skip`. Blank search skips text matching while retaining other filters. Use `search=%23hike` to search for a hashtag. Location and dates no longer participate in search.

**Release order for owner review.** Update all API instances first and verify an edit against a synthetic historical post. Then publish the matching frontend assets together. The previous API could clear omitted values on edit, so avoid pairing it with the new UI. If rollback is needed, revert the frontend first and keep the compatible API active while new clients may be cached. Retain legacy reads and columns until old clients are retired and the owner separately approves any cleanup. This change requires no migration or backfill.

## Authentication

Vortex uses token-based authentication.

After successful authentication, users receive a JWT access token that can be used to access protected endpoints.

Passwords are hashed before being stored in the database. Plain-text passwords are never stored.

New access tokens have an explicit access purpose. REST and WebSocket authentication require a valid signature, an unexpired integer expiry and an existing account. Signed legacy access tokens with only user_id and exp continue through their original expiry. Verification and reset tokens cannot authorize user requests. Public account lookups require authentication and omit email. Use `/users/me` for the signed-in account.

Verification and password reset links use environment-based application URLs so the same application code can work correctly in local development and production.

## Email

Vortex sends transactional emails for account verification and password reset.

Email configuration is stored through environment variables instead of being hard-coded into the application.

Local development suppresses provider delivery. The tests capture verification and reset links in memory. Only the approved HTTPS frontend and API pair enables Resend with a configured key.

### Authentication screens

Sign in, registration and password recovery use the same form layout and saved theme. At 768px and wider the supplied mountain photograph fills the left panel. Smaller screens use the available width for the form. See the [desktop and phone screenshots and local review steps](docs/spec-07/README.md).

### Password recovery

Choose **Forgot password?** on Login or visit `/reset-password/`. The request form uses anonymous `POST /forgot-password` and returns the same confirmation for registered and unknown addresses. In a configured environment the recipient receives a 15-minute link. The browser strips its fragment from history and keeps the token in memory only. Reopen the email if you reload the page before submitting. Enter and confirm the new password. On success, return to Login and sign in normally.

The API verifies the reset token purpose, signature, expiry and binding to the current password state. A successful change invalidates all previously issued reset links for that account, including simultaneous attempts. Existing access sessions keep their original expiry. Users with links issued before this change must request a new link. The release guide covers the transition.

For an offline test, run the [isolated browser suite](#testing). It visits the real forms, opens a synthetic link captured in memory, rejects mismatched passwords and link reuse, then checks old and new logins. Local manual requests never send email. No development inbox or token-returning API is exposed.

## Local Development

### 1. Clone the repository

```bash
git clone https://github.com/EdisXT/socialmediaserver.git
cd socialmediaserver
```

### 2. Create the environment file

The repository contains `.env.example`, which documents the environment variables required by the application.

Create your local environment file:

```bash
cp -n .env.example .env
```

For development only, set matching local PostgreSQL and API database names, users and passwords. Generate a unique local signing key and use disabled mail and the exact loopback URLs in the example. Keep production settings, volumes and project names separate. For a fresh local Compose database use the explicit migration step below. For an existing one first verify its identity and revision.

The real `.env` file should never be committed to Git.

### 3. Start the development environment

```bash
docker compose -f docker-compose-dev.yml up -d postgres
# Only for a newly created disposable development database
docker compose -f docker-compose-dev.yml build api
docker compose -f docker-compose-dev.yml run --rm api python -m alembic upgrade head
docker compose -f docker-compose-dev.yml up api
```

The development environment includes the FastAPI application and PostgreSQL.

The API is available locally at:

```text
http://127.0.0.1:8000
```

The development configuration supports source code mounting and automatic application reload to make backend development faster.

### Using host Uvicorn with the existing development database

If you run Uvicorn on the host and PostgreSQL in Docker Desktop, start Docker Desktop and the database before Uvicorn. From the project root, for the existing initialized development container run

```sh
docker compose -f docker-compose-dev.yml start postgres
docker compose -f docker-compose-dev.yml exec postgres pg_isready -h 127.0.0.1
```

Wait for “accepting connections”. Host Uvicorn uses `DATABASE_HOSTNAME=127.0.0.1` and `DATABASE_PORT=5433`. Inside Compose the API uses `postgres:5432`. Use one API process on port 8000. For local development keep `RESEND_API_KEY=disabled` and both URL settings on loopback. Start host Uvicorn only if it is not already running.

```sh
ALLOW_LOCAL_MEDIA=true venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log
```

If login fails while the frontend loads, inspect the actual POST status. A successful CORS preflight or API root response does not exercise PostgreSQL. Check the database first for a 503. Keep the exact origin allowlist intact.

### 4. Serve the static frontend

For isolated development without a Docker build, use [the disposable PostgreSQL and API instructions](BASELINE.md#reproduce-locally). Use a separate terminal at the repository root for the static server.

```sh
venv/bin/python -m http.server 5500 --directory travelsocial --bind 127.0.0.1
```

Open http://127.0.0.1:5500/ in a fresh browser profile. The local API is http://127.0.0.1:8000. The shell also accepts http://localhost:5500. Use HTTP because the browser loads modules and fragments over the same origin. Other development ports display a configuration error. External uploads are disabled locally. The local browser handles test photos without Cloudinary credentials.

#### If startup stays on Loading Vortex

Use http://127.0.0.1:5500/ and hard refresh once (Cmd+Shift+R on macOS). Keep site data intact so local photos survive. In Network, confirm the document comes from the intended static server and all JavaScript requests share the same version query. Run only one static server on the selected address and port.

The shell loads one bootstrap module. It catches module loading and initialization failures and offers Reload. The browser revalidates view fragments. The current release uses `?v=07-auth` on the entry, imports, stylesheets and fragment requests. Update those and the live test imports together on a new release. The Node suite checks that these match. Static caches must respect query strings and revalidate the HTML shell.

#### Test photos offline

Local photo writes require `ALLOW_LOCAL_MEDIA=true` on the development API. Development Compose sets this automatically. For host Uvicorn, restart with the command above. The API also checks both configured loopback URLs and the database hostname. Only generated UUID photo paths may be saved locally. Offline copies of existing URLs never change the database.

The setting defaults to false and production Compose pins it to false. New non-null post covers, attachments and avatars must then use HTTPS delivery URLs from the app's Cloudinary account. Invalid writes return HTTP 422. Existing records remain readable. Omit unchanged image fields when editing older records.

1. Use a verified local test account and non-sensitive JPEG, PNG, WebP, GIF or AVIF files. In Create, preview two distinct photos and publish with a unique title. The local API receives the post and opaque references under `/__vortex_photos__/`. The files stay in this browser's Cache Storage. Those references are cache keys and have no HTTP route.
2. Reload Home, cycle both ways, bookmark the post, search by title in Explore and open the Profile and Saved cards. Check the modal arrows. In the Network panel check that neither the Cloudinary API nor its delivery host was contacted.
3. For existing app Cloudinary photos or local example.com fixtures, choose **Use local copy** on Home, Explore or in the post modal. Select the matching file for each missing slide. This associates a file with that URL in the browser only. Matching cards share it. The database stores links and cannot reconstruct the original files. Other remote hosts remain blocked locally.
4. Keep the same browser profile and address. Switching between localhost and 127.0.0.1 changes storage. All accounts using this browser origin share the cache, which persists after logout or post deletion. Browser eviction or clearing **Application → Cache Storage → vortex-local-photos-v1** removes the local files. Reattach copies as needed. Use a dedicated test profile. The same storage policy applies to new local avatars.

A static server must serve the contents of `travelsocial/` at the site root. Preserve all nested directories and return real files with HTML, CSS and JavaScript MIME types. For a local Nginx check, point a **local-only** static server block at this directory, include the standard MIME types, and use `try_files $uri $uri/ =404` under `location /`. The repository's `nginx` template proxies to FastAPI and does not describe a static virtual host. With the local server listening on 5500, verify the nested paths and confirm that missing files return 404. Do not run both servers on that port.

```sh
for asset in views/home.html views/post-modal.html css/base.css js/bootstrap.js js/app.js js/local-media.js js/components/post-card.js js/utils/dom.js images/auth-background.png; do
    curl --fail --silent --show-error --head "http://127.0.0.1:5500/$asset"
done
curl --head http://127.0.0.1:5500/views/missing.html
```

### Frontend ownership

| Path under travelsocial | Responsibility |
|---|---|
| index.html, js/bootstrap.js, js/app.js | Sidebar, mobile controls, startup, fixed list of same-origin fragments, one initialization cycle and visible retry on failure |
| views/{home,explore,messages,notifications,profile,saved,create,auth}.html | One script-free section per feature, mounted in the same document before binding |
| views/post-modal.html | Shared profile and saved trip viewer |
| js/local-media.js | Browser-only photo storage and offline copies for local testing |
| js/config.js, js/api.js | Exact origins and upload policy, then token storage, bearer headers, forms, JSON, status codes, upload transport and safe errors |
| js/navigation.js | View switching, enter and leave hooks, theme, mobile menu, focus |
| reset-password/index.html, js/reset-password.js | Standalone same-origin request and confirmation forms using the anonymous API client |
| js/auth.js | Registration, verification resend, login and logout. Verification links still open the API |
| js/feed.js, js/components/post-card.js | Home paging, recommendations, follows, owner actions, shared feed/search/saved rendering, photos, likes, comments, bookmarks and profile links |
| js/posts.js | Composer, local previews, compression, image and tag attachment, editing and deletion |
| js/explore.js | First-open discovery, trip search, sort and traveler search |
| js/profiles.js | Own and traveler profiles, edit and avatar controls, follows, trips, modal and handoff to Messages |
| js/messages.js, js/realtime.js | Live connection, inbox and history reconciliation, acknowledgement, send, mobile back and profile link |
| js/notifications.js, js/saved.js | Notification count/list/read controls and bookmarked trip refresh/removal |
| js/utils/dom.js | Safe nodes and image URLs, keyboard activation, pending write locks and cancellation of stale reads |
| css/base.css, css/components.css, css/navigation.css | Theme variables and typography, shared controls and focus, shell and mobile layout |
| css/{auth,create,explore,feed,messages,notifications,profile,saved}.css | Corresponding feature styles and breakpoints, including modal styles in profile.css |
| images/ | Existing local artwork |

Before this split the page loaded config, auth, posts, profiles, feed, notifications, messages, saved and navigation as classic scripts. The archived all-in-one script repeated API, token and form declarations, profile and post actions, notifications, chat, carousel and login handlers. Its old manual profile and inbox buttons had no matching elements. Navigation and inbox entry now own those loads. The profile Message button hands off to one conversation loader. No second document handler opens the same conversation. Notifications retain the signed-in ten-second count refresh. Explore loads posts on first open and keeps its results when revisited.

## Database Migrations

No new schema revision is required at head `1a5ec1408e23`. Inspect the migration files before considering any other starting revision. Rehearse only in an isolated cluster with `venv/bin/python tests/migration_smoke.py`. It creates its own loopback cluster, compares synthetic records through the last existing migration and runs Alembic’s metadata check. Follow the [backup and migration gate](docs/release-readiness.md#backup-and-schema-gate) for any shared environment.

## Testing

The backend includes automated tests using pytest and FastAPI's testing utilities.

From the repository root, run the frontend checks with Node 24 (no package install).

```sh
node --test tests/config.test.js
```

For PostgreSQL and Chrome, follow the first shell block in [BASELINE.md](BASELINE.md#reproduce-locally) using a new temporary cluster. In the same shell, before starting either manual server, run the opt-in browser suite. It uses the existing pytest fixtures, a temporary Chrome profile, intercepted mail and real browser-local photo storage. The test server uses a free loopback port and forwards requests to the FastAPI test client. Only the test copy of the browser configuration accepts that temporary port. No separate API server is needed. Set `CHROME` to an existing Chrome executable if it is outside the default macOS location.

```sh
"$root/venv/bin/python" -m pytest -q "$root/tests/browser_smoke.py"
```

For manual checks, start the fresh disposable API and static server described above. Test registration and resend with synthetic data. To sign in without email, stop the local API, run the following in that same temporary shell **only against the new local database**, then restart the API with the same settings. This verifies just the synthetic account you registered as `local@example.com`.

```sh
"$root/venv/bin/python" - <<'PY'
from app import database, models
url = database.engine.url
assert (url.host, url.port, url.database) == ("127.0.0.1", 55487, "socialmedia")
with database.SessionLocal.begin() as db:
    db.query(models.User).filter_by(email="local@example.com").one().is_verified = True
PY
```

1. Log in, check that Network shows local requests only, toggle the theme and reload. Visit every sidebar and mobile menu item.
2. Preview two photos, cycle through them, remove one and clear the rest. Publish a text trip with an optional trip type and tags. Confirm that Create and Edit omit location and dates, including in the Network request bodies. Like, comment, bookmark, search by tag, open Saved and close the modal with Escape. Check one write per action.
3. Edit your profile home country, check the trip grid and modal for empty location rows, and use a second disposable account for follow, chat, unread history, mobile back and notifications. Edit and delete only your synthetic post. Log out and check for a quiet Network panel.
4. Block one view request in browser developer tools and reload. Check that startup offers Reload without initializing partial views. Unblock the request and retry.
5. Stop the test servers and exit the disposable shell to stop PostgreSQL.


The CI environment starts a PostgreSQL test database so automated tests can run against a database separate from production data.

External email delivery is mocked during automated testing so tests do not send real verification or password reset emails.

## Docker

The Dockerfile copies the Python application, migration files and dependency manifest. The build allowlist excludes local configuration, keys, version control, tests and virtual environments. Development Compose exposes only loopback ports 8000 and 5433 and mounts source directories read-only.

Production Compose is an alternative to systemd. It requires an owner-approved `VORTEX_API_IMAGE` digest, `VORTEX_PROXY_IP` for the trusted proxy and a separate protected environment. Both production templates require live settings and disable local media. Never reuse development credentials or volumes. See the [deployment order and checks](docs/release-readiness.md#deployment-order).

## CI/CD

[Vortex checks](.github/workflows/vortex-checks.yml) runs tests on pull requests and pushes to main without deployment credentials. After the owner verifies and enables the initial v2 cutover, [Deploy production](.github/workflows/deploy-production.yml) deploys the current main commit after its push checks succeed. Manual runs use the same checks. Review the [existing server requirements and activation steps](.github/deploy/README.md) before enabling deployment.

## Security

The application includes several security practices:

* Password hashing
* JWT authentication
* OAuth2 password flow
* Protected API endpoints
* Email verification
* Password reset tokens
* CORS configuration
* HTTPS in production
* Environment-based configuration
* Secrets excluded from version control

The current candidate reads application credentials from environment variables. Earlier Compose revisions contained literal credentials. Follow the [owner response procedure](docs/owner-verification.md#2-credential-response-and-rotation) before any release.

The `.env` file is excluded through `.gitignore`, while `.env.example` documents the required configuration without containing real credentials.

## Project Structure

```text
socialmediaserver/
├── .github/
│   └── workflows/
│       ├── deploy-production.yml
│       └── vortex-checks.yml
│
├── alembic/
│   └── versions/
│
├── app/
│   ├── realtime/
│   ├── post_access.py
│   ├── worker.py
│   ├── routers/
│   ├── calculations.py
│   ├── config.py
│   ├── database.py
│   ├── email_utils.py
│   ├── main.py
│   ├── models.py
│   ├── oauth2.py
│   ├── schemas.py
│   └── utils.py
│
├── tests/
│
├── travelsocial/
│   ├── reset-password/
│   ├── index.html
│   ├── views/
│   ├── css/
│   ├── js/
│   │   ├── app.js
│   │   ├── components/
│   │   └── utils/
│   └── images/
│
├── docs/
├── .dockerignore
├── .env.example
├── .gitignore
├── alembic.ini
├── docker-compose-dev.yml
├── docker-compose-prod.yml
├── Dockerfile
├── gunicorn.service
├── nginx
├── requirements.txt
└── README.md
```

## Development Process

Vortex started as a backend API project and was expanded over time into a deployed full-stack application.

Development included designing database models, implementing REST endpoints, adding authentication, creating migrations, testing endpoints, connecting a frontend, containerizing the development environment, configuring a Linux production server, setting up HTTPS, and setting up automated checks with an owner-controlled release process.

The project also required debugging differences between local development, automated testing, and production environments.

## What I Learned

Building Vortex gave me practical experience with the full lifecycle of a web application.

Some of the main areas I worked with include:

* Designing REST APIs with FastAPI
* Modeling relational data with PostgreSQL and SQLAlchemy
* Creating and applying database migrations
* Implementing authentication and authorization
* Managing JWT access tokens
* Hashing and storing passwords securely
* Implementing email verification and password reset flows
* Connecting a JavaScript frontend to a REST API
* Implementing social relationships between users and content
* Writing automated API tests
* Testing against a PostgreSQL test database
* Containerizing development environments with Docker
* Managing configuration through environment variables
* Building GitHub Actions workflows
* Deploying a Python web application to Linux
* Configuring Gunicorn and Nginx
* Configuring domains and HTTPS
* Debugging application behavior across development, testing, and production

## Future Improvements

Vortex is an ongoing project. Areas that can be expanded include:

* Additional automated test coverage
* Improved frontend responsiveness and design
* More advanced travel discovery and recommendation features
* Improved search
* Application monitoring
* Structured production logging
* Performance optimization
* More advanced deployment automation
* Improved email deliverability

## Author

Edis Aviles

Computer Science student focused on full-stack software engineering.
