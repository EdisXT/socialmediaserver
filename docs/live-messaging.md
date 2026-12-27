# Direct messaging

## Data flow

1. A signed-in document opens one connection to `/ws/messages` on its validated API origin. Production uses WSS. The local frontend can use WS on loopback. The first JSON frame is `{"type":"auth","token":"<access token>"}` within five seconds. Never include the token in URLs, logs, screenshots or support tickets.
2. The worker verifies the same signed access claims as REST, including expiration, purpose and existing account. It runs the short database lookup off the event loop. It sends `{"type":"ready"}` only after PostgreSQL LISTEN is active and the socket is registered. Each worker owns one dedicated async autocommit connection and an in-memory set of queues per authenticated user.
3. `POST /messages/` is the sole send path. It accepts `receiver_id` and `content`. The authenticated user supplies the sender identity. The server trims content and accepts 1–2,000 characters. Old messages remain readable. A transaction-scoped PostgreSQL advisory lock serializes sends per account across workers. The 31st send within a rolling minute receives 429 and Retry-After.
4. A single transaction inserts the message, creates the existing general notification and calls parameterized `pg_notify` on `vortex_messages_v1`. Rollback discards all three. After commit each listening worker routes the event only to sockets owned by the two participants. A `message.created` event contains message_id, sender_id and receiver_id. A `message.read` event contains reader_id, peer_id and through_message_id. No body, username, access token or arbitrary subscription crosses this channel.
5. The client coalesces events and refreshes authorized REST data. It uses message IDs for stable rows and duplicate suppression. It confirms a send only after HTTP 201 with an ID. A lost confirmation triggers reconciliation and a warning before manual retry. A manual retry can duplicate a committed message. There is no automatic resend or exactly-once guarantee.

## Read and recovery behavior

- `GET /messages/conversations` returns the last message and unread count for each peer. History and inbox use creation time and ID for deterministic ties.
- `GET /messages/{peer}?mark_read=false` returns history and the first unread ID without changing rows. Omitting the parameter preserves legacy read-on-fetch behavior. The browser keeps the divider and acknowledges only the visible active chat, through the last displayed incoming bubble.
- `POST /messages/{peer}/read` accepts `{"through_message_id":123}`. The boundary must be an incoming message from this peer to the authenticated account. Acknowledgement applies to inbound rows through the displayed (created_at, id) pair. Success returns 204, including repeats. Only changes trigger an event. General Notifications have independent read controls.
- NOTIFY is transient. The listener reconnects with backoff up to 30 seconds and invalidates existing sockets on outage. After ready, reconnect, focus or returning to a visible tab the client requests current state. While disconnected, visible Messages uses a 12-second REST fallback. The normal 10-second general notification check stays under its existing owner. Full history snapshots can become costly in very long chats.
- The browser sends a ping every 25 seconds. Reconnection waits about 1, 2, 4, 8, 16 and then 30 seconds with jitter. Logout, a changed account or page exit closes the stream. Invalid or expired credentials (4401) return to sign-in. Protocol violations close with 1008. Capacity, listener outage, idle and timeouts use 1013. Missing or disallowed origins and query strings are rejected before upgrade.

## Local verification

Use only the disposable PostgreSQL setup in [BASELINE](../BASELINE.md#reproduce-locally) and synthetic accounts. The dedicated live runner below creates a separate password-protected temporary loopback cluster and restarts only that cluster. Run from the repository root with the existing virtual environment, PostgreSQL tools, Node and Chrome. Set CHROME if necessary.

```sh
venv/bin/python tests/live_messaging.py
```

The runner starts two Uvicorn processes, serves the static application on temporary test origins, and adds those origins only in the runner. It tests real logins, private socket delivery to multiple tabs, rollback, broker and worker restart, three separate Chrome profiles and concurrent sends. Test data and browser profiles remain under a private temporary directory. The normal pytest suite uses rolled-back schemas and a listener stub. The separate browser smoke suite exercises REST without WebSockets.

For a manual check, run the local API on port 8000 and the static site on port 5500. Use separate browser profiles for verified test users A, B and C.

1. In A, open B's profile and choose Message. Have B open A. Send a short message and reply without refreshing. Use Shift+Enter for a line break. Confirm a single bubble per send and literal display of quotes, emoji and markup.
2. Leave B on the mobile conversation list or another tab. Send from A. Confirm the unread count and return to the chat to see the divider. Verify that reading chat does not clear general Notifications. Scroll up in a long history and confirm a new message preserves the reading position.
3. Check that C has no A–B conversation or notification. Send from C to B while B reads A and verify that the open conversation does not switch.
4. Take B offline, send from A and restore B's connection. Check that B catches up without reloading. Log out of B and verify no stream is left. Do not inspect or share authentication frames.

## Deployment plan and release gates

The repository templates now include socket-specific forwarding, shared limits and transport bounds. A disposable local Nginx TLS test and a four-process test passed. The actual TLS vhost, Gunicorn service and Cloudflare remain unverified. See the [release procedure](release-readiness.md).

- Preserve multiple ASGI workers with lifespan enabled. Budget one dedicated PostgreSQL connection per worker beyond the request pool. Use session-capable database connections for LISTEN. Verify database permissions and listener recovery.
- Verify WSS and HTTP/1.1 upgrade forwarding through the actual TLS virtual host, Nginx and Cloudflare. Forward Upgrade, Connection, Host and the trusted HTTPS scheme. Use timeouts above the heartbeat interval, for example 120 seconds. Trust forwarded addresses only from known proxies. Disable sensitive request and frame logging. Check CSP connect-src permits the approved API and WSS origins.
- Apply **shared** pre-upgrade connection and handshake rate limits at the proxy using trusted client addresses. For example, use Nginx shared limit_conn and limit_req zones for the socket path with 20 connections and 60 attempts per minute per IP. Verify rejection and normal multiple tabs across workers. App counters alone are worker-local. This proxy verification is mandatory before release.
- Each worker caps connections at 500 total, 32 awaiting authentication, 20 per address and 5 per account. Attempts are capped at 1,200 per minute per worker and 60 per minute per address. Each socket has 32 queued events and a five-second write deadline. Idle timeout is 90 seconds. Pings more frequent than five seconds are rejected. Only text JSON up to 4,096 UTF-8 bytes is accepted. Configure equivalent transport limits before ASGI buffering (test runner uses ws_max_size 4096 and ws_max_queue 8).
- Repeat the [access and cross-account checks](release-readiness.md#manual-verification) with synthetic accounts before release. Draft visibility and tag ownership have local regression coverage.
