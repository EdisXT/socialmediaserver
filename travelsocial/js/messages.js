import { post, request, session } from "./api.js?v=05-recovery";
import { activate, avatar, button, byId, el, reader } from "./utils/dom.js?v=05-recovery";
import { connectMessages } from "./realtime.js?v=05-recovery";

const time = value => new Date(value).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

export function initMessages(navigate, refreshCount) {
    const list = byId("conversations-container");
    const chat = byId("messages-container");
    const layout = document.querySelector(".messages-layout");
    const search = byId("conversation-search-input");
    const input = byId("message-input");
    const form = byId("message-form");
    const send = form.querySelector("button");
    const status = el("div", "action-status");
    status.role = "status";
    const syncStatus = el("div", "action-status");
    syncStatus.role = "status";
    form.before(syncStatus, status);
    const listReads = reader(list);
    const history = reader(chat);
    const link = byId("conversation-profile-link");
    const drafts = new Map();
    let peer, active, conversations = [];

    function renderList() {
        const query = search.value.trim().toLowerCase();
        const rows = conversations.filter(row => (row.user.username || "User").toLowerCase().includes(query));
        list.replaceChildren(...rows.map(row => {
            const user = row.user;
            const control = button("conversation open-conversation-button", "", () => select(user));
            control.dataset.userId = user.id;
            control.append(el("div", "conversation-avatar", avatar(user)),
                el("div", "conversation-info", el("div", "conversation-top-row",
                    el("strong", "", user.username || "User"), el("span", "conversation-time", time(row.last_message_at))),
                el("div", "conversation-bottom-row", el("span", "conversation-preview", row.last_message),
                    row.unread_count ? el("span", "conversation-unread", row.unread_count) : null)));
            return control;
        }));
        if (!rows.length) list.textContent = query ? "No matching conversations." : "No conversations yet.";
    }
    search.oninput = renderList;
    function refreshList() {
        listReads.load(signal => request("/messages/conversations", { signal }), data => {
            conversations = data;
            renderList();
        });
    }
    const uncertain = new Set();
    const rows = new Map();
    let messages = [], divider, sending = false, acknowledging = false;
    let batch, historyPeer;
    const visible = () => active && !document.hidden && peer &&
        (innerWidth > 768 || layout.classList.contains("mobile-conversation-open"));

    function controls() {
        input.disabled = !peer;
        send.disabled = !peer || sending || uncertain.has(peer.id);
    }

    // Read through the last displayed incoming bubble, never the server's
    // current tail. A later arrival or an off-screen message stays unread.
    async function acknowledge() {
        if (acknowledging || !visible()) return;
        const rect = chat.getBoundingClientRect();
        if (!rect.height || rect.bottom <= 0 || rect.top >= innerHeight) return;
        const bottom = Math.min(rect.bottom, innerHeight);
        const boundary = messages.findLastIndex(message => message.sender_id === peer.id &&
            !message.is_read && rows.get(message.id).getBoundingClientRect().bottom <= bottom + 1);
        if (boundary < 0) return;
        const snapshot = messages;
        acknowledging = true;
        try {
            await post("/messages/" + peer.id + "/read", { through_message_id: snapshot[boundary].id });
            for (let i = 0; i <= boundary; i++) snapshot[i].is_read = true;
            if (active) refreshList();
        } catch {
            if (messages === snapshot) syncStatus.replaceChildren("Couldn’t update read status. ",
                button("", "Retry", refreshHistory));
            return;
        } finally {
            acknowledging = false;
        }
        requestAnimationFrame(acknowledge);
    }
    chat.addEventListener("scroll", acknowledge);
    window.addEventListener("scroll", acknowledge);
    window.addEventListener("resize", acknowledge);

    function renderHistory(data) {
        syncStatus.textContent = "";
        const initial = !rows.size;
        const pinned = chat.scrollHeight - chat.scrollTop - chat.clientHeight < 60;
        if (initial) chat.replaceChildren();
        messages = data.messages;
        let previous;
        for (const message of messages) {
            let row = rows.get(message.id);
            if (!row) {
                const incoming = message.sender_id === peer.id;
                row = el("div", incoming ? "message-row received" : "message-row sent",
                    incoming ? el("div", "message-avatar", avatar(peer)) : null,
                    el("div", "message-bubble", el("span", "message-text", message.content),
                        el("small", "message-time", time(message.created_at))));
                row.dataset.messageId = message.id;
                rows.set(message.id, row);
                if (previous) previous.after(row);
                else chat.prepend(row);
            }
            if (!divider && message.id === data.first_unread_message_id) {
                divider = el("div", "new-messages-divider", el("span", "", "New Messages"));
                row.before(divider);
            }
            previous = row;
        }
        if (initial && divider) chat.scrollTop += divider.getBoundingClientRect().top - chat.getBoundingClientRect().top;
        else if (initial || pinned) chat.scrollTop = chat.scrollHeight;
        if (!messages.length) chat.textContent = "No messages yet.";
        if (uncertain.delete(peer.id)) {
            status.textContent = "Delivery uncertain. Check this conversation before sending again.";
            controls();
        }
        requestAnimationFrame(acknowledge);
    }

    function refreshHistory() {
        if (!visible()) return;
        const user = peer;
        return history.load(signal => request("/messages/" + user.id + "?mark_read=false", { signal }), data => {
            if (visible() && peer === user) renderHistory(data);
        }, () => {
            if (!rows.size) chat.textContent = "";
            syncStatus.replaceChildren("Couldn’t refresh messages. ", button("", "Retry", refreshHistory));
        });
    }

    // Coalesce bursts and the sender's REST confirmation with the socket echo.
    // A read event or a different peer must not replace the open conversation.
    function schedule(historyNeeded) {
        if (historyNeeded) historyPeer = peer;
        batch ??= setTimeout(() => {
            batch = null;
            if (!document.hidden && session.token) {
                refreshList();
                refreshCount();
                if (historyPeer && historyPeer === peer) refreshHistory();
            }
            historyPeer = null;
        }, 60);
    }
    const recent = new Set();
    function invalidate(event) {
        const key = event.type + ":" + (event.message_id ?? event.through_message_id);
        if (recent.has(key)) return;
        recent.add(key);
        if (recent.size > 256) recent.delete(recent.values().next().value);
        const matches = visible() && event.type === "message.created" &&
            [event.sender_id, event.receiver_id].includes(peer.id);
        schedule(matches);
    }
    connectMessages(byId("live-status"), full => {
        if (!document.hidden && (full || active)) schedule(Boolean(visible()));
    }, invalidate);

    function select(user) {
        if (peer) drafts.set(peer.id, input.value);
        history.cancel();
        syncStatus.textContent = "";
        peer = user;
        messages = [];
        rows.clear();
        divider = null;
        input.value = drafts.get(user.id) || "";
        controls();
        status.textContent = "";
        byId("conversation-title").textContent = user.username || "User";
        byId("conversation-header-avatar").replaceChildren(avatar(user));
        byId("conversation-status").textContent = "View traveler profile";
        layout.classList.toggle("mobile-conversation-open", innerWidth <= 768);
        chat.textContent = "Loading messages…";
        refreshHistory();
    }
    controls();
    activate(link, () => { if (peer) navigate("profile", peer.id); });
    input.onkeydown = event => {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            form.requestSubmit();
        }
    };
    form.onsubmit = async event => {
        event.preventDefault();
        if (!visible() || send.disabled) return;
        const user = peer;
        const content = input.value.trim();
        if (!content || [...content].length > 2000) {
            status.textContent = "Enter a message of 1 to 2,000 characters.";
            return;
        }
        sending = true;
        controls();
        status.textContent = "";
        try {
            const saved = await request("/messages/", {
                method: "POST", body: { receiver_id: user.id, content },
                expectedStatus: 201, signal: AbortSignal.timeout(15000)
            });
            if (!Number.isInteger(saved?.id)) throw new Error("Missing confirmation");
            if (drafts.get(user.id)?.trim() === content) drafts.delete(user.id);
            if (peer?.id === user.id && input.value.trim() === content) input.value = "";
            schedule(peer?.id === user.id);
        } catch (error) {
            if (!error.status || error.status >= 500) {
                uncertain.add(user.id);
                if (peer?.id === user.id) {
                    status.textContent = "Delivery uncertain. Checking messages…";
                    refreshHistory();
                }
            } else if (peer?.id === user.id) status.textContent = error.message;
        } finally {
            sending = false;
            controls();
        }
    };
    byId("mobile-messages-back-button").onclick = () => {
        history.cancel();
        layout.classList.remove("mobile-conversation-open");
        refreshList();
        search.focus();
    };
    window.matchMedia("(max-width: 768px)").addEventListener("change", event => {
        if (!event.matches) {
            layout.classList.remove("mobile-conversation-open");
            if (visible()) refreshHistory();
        }
    });
    return {
        enter(user) {
            active = true;
            refreshList();
            if (user) select(user);
            else refreshHistory();
        },
        leave() {
            active = false;
            layout.classList.remove("mobile-conversation-open");
            history.cancel();
            listReads.cancel();
        }
    };
}
