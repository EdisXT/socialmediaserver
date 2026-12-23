import { session } from "./api.js?v=05-recovery";
import { apiOrigin } from "./config.js?v=05-recovery";

export function streamUrl(origin) {
    const url = new URL("/ws/messages", apiOrigin(origin));
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    return url.href;
}

// One connection per signed-in document. Reconnects always take a REST snapshot.
export function connectMessages(status, reconcile, invalidate) {
    const token = session.token;
    if (!token) return;
    let socket, retry, heartbeat, fallback, deadline;
    let attempts = 0, stopped = false, ready = false;
    const current = () => !stopped && session.token === token;
    function disconnected() {
        ready = false;
        clearTimeout(deadline);
        clearInterval(heartbeat);
        if (!current()) return;
        status.textContent = "Live updates disconnected. Checking periodically…";
        fallback ??= setInterval(() => {
            if (current() && !document.hidden) reconcile(false);
        }, 12000);
        if (!retry && navigator.onLine) {
            const delay = Math.min(29500, 1000 * 2 ** attempts++) + Math.random() * 500;
            retry = setTimeout(connect, delay);
        }
    }
    function connect() {
        clearTimeout(retry);
        retry = null;
        if (!current() || socket) return;
        if (!navigator.onLine || !window.WebSocket) return disconnected();
        let ws;
        try {
            ws = new WebSocket(streamUrl(location.origin));
        } catch {
            return disconnected();
        }
        socket = ws;
        deadline = setTimeout(() => ws.close(), 10000);
        ws.onopen = () => {
            if (socket === ws && current()) ws.send(JSON.stringify({ type: "auth", token }));
        };
        ws.onmessage = event => {
            if (socket !== ws || !current()) return;
            let data;
            try { data = JSON.parse(event.data); } catch { return ws.close(); }
            if (!ready && data?.type === "ready") {
                ready = true;
                attempts = 0;
                clearTimeout(deadline);
                clearInterval(fallback);
                fallback = null;
                status.textContent = "";
                heartbeat = setInterval(() => {
                    if (ws.readyState === WebSocket.OPEN) ws.send('{"type":"ping"}');
                }, 25000);
                reconcile(true);
            } else if (ready && ["message.created", "message.read"].includes(data?.type)) {
                invalidate(data);
            } else ws.close();
        };
        ws.onclose = event => {
            if (socket !== ws) return;
            socket = null;
            if (event.code === 4401 && current()) {
                status.textContent = "Session expired. Sign in again.";
                return session.expire();
            }
            disconnected();
            if (event.code === 1008) status.textContent = "Live connection rejected. Using periodic updates.";
        };
    }
    function stop() {
        stopped = true;
        clearTimeout(retry);
        retry = null;
        clearInterval(fallback);
        fallback = null;
        socket?.close();
        socket = null;
        disconnected();
    }
    function resume() {
        if (!current() || document.hidden) return;
        if (!socket && !retry) connect();
        reconcile(true);
    }
    window.addEventListener("pagehide", stop);
    window.addEventListener("vortex-logout", stop);
    window.addEventListener("storage", () => {
        if (session.token !== token) {
            stop();
            location.reload();
        }
    });
    window.addEventListener("pageshow", event => {
        if (!event.persisted) return;
        if (session.token !== token) return location.reload();
        stopped = false;
        resume();
    });
    window.addEventListener("online", () => { connect(); resume(); });
    window.addEventListener("offline", () => {
        socket?.close();
        socket = null;
        disconnected();
    });
    window.addEventListener("focus", resume);
    document.addEventListener("visibilitychange", resume);
    status.textContent = "Connecting…";
    connect();
}
