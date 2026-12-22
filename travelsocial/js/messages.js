import { post, request } from "./api.js?v=02-media";
import { activate, avatar, button, byId, el, reader, submit } from "./utils/dom.js?v=02-media";

const time = value => new Date(value).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

export function initMessages(navigate) {
    const list = byId("conversations-container");
    const chat = byId("messages-container");
    const layout = document.querySelector(".messages-layout");
    const search = byId("conversation-search-input");
    const input = byId("message-input");
    const form = byId("message-form");
    const send = form.querySelector("button");
    const status = el("div", "action-status");
    status.role = "status";
    form.before(status);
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
    function refreshHistory() {
        const user = peer;
        return history.load(signal => request("/messages/" + user.id, { signal }), data => {
            const fragment = document.createDocumentFragment();
            for (const message of data.messages) {
                if (message.id === data.first_unread_message_id) {
                    fragment.append(el("div", "new-messages-divider", el("span", "", "New Messages")));
                }
                const incoming = message.sender_id === user.id;
                fragment.append(el("div", incoming ? "message-row received" : "message-row sent",
                    incoming ? el("div", "message-avatar", avatar(user)) : null,
                    el("div", "message-bubble", el("span", "message-text", message.content),
                        el("small", "message-time", time(message.created_at)))));
            }
            chat.replaceChildren(fragment);
            if (!data.messages.length) chat.textContent = "No messages yet.";
            const divider = chat.querySelector(".new-messages-divider");
            if (divider) divider.scrollIntoView({ block: "start" });
            else chat.scrollTop = chat.scrollHeight;
        }).then(() => {
            if (active && peer === user) refreshList();
        });
    }
    function select(user) {
        if (peer) drafts.set(peer.id, input.value);
        peer = user;
        input.value = drafts.get(user.id) || "";
        if (input.disabled) send.disabled = input.disabled = false;
        status.textContent = "";
        byId("conversation-title").textContent = user.username || "User";
        byId("conversation-header-avatar").replaceChildren(avatar(user));
        byId("conversation-status").textContent = "View traveler profile";
        layout.classList.toggle("mobile-conversation-open", innerWidth <= 768);
        chat.textContent = "Loading messages…";
        refreshHistory();
    }
    send.disabled = input.disabled = true;
    activate(link, () => { if (peer) navigate("profile", peer.id); });
    submit(form, status, async () => {
        const user = peer;
        const content = input.value.trim();
        if (!user || !content) return;
        try {
            await post("/messages/", { receiver_id: user.id, content });
        } catch (error) {
            if (user === peer) throw error;
            return;
        }
        if (drafts.get(user.id)?.trim() === content) drafts.delete(user.id);
        if (peer === user && input.value.trim() === content) input.value = "";
        if (!active) return;
        if (peer === user) await refreshHistory();
        else refreshList();
    });
    byId("mobile-messages-back-button").onclick = () => {
        layout.classList.remove("mobile-conversation-open");
        search.focus();
    };
    window.addEventListener("resize", () => {
        if (innerWidth > 768) layout.classList.remove("mobile-conversation-open");
    });
    return {
        enter(user) {
            active = true;
            if (user) select(user);
            else if (peer && innerWidth > 768) refreshHistory();
            else refreshList();
        },
        leave() {
            active = false;
            layout.classList.remove("mobile-conversation-open");
            history.cancel();
            listReads.cancel();
        }
    };
}
