import { request } from "./api.js?v=05-recovery";
import { button, byId, el, picture, reader, run } from "./utils/dom.js?v=05-recovery";

const verbs = new Map([
    ["follow", "followed you"], ["like", "liked your post"],
    ["comment", "commented on your post"], ["message", "sent you a message"]
]);

export function initNotifications() {
    const list = byId("notifications-container");
    const count = byId("sidebar-notification-count");
    const reads = reader(list);
    const all = byId("mark-all-read-button");
    const status = el("div", "action-status");
    status.role = "status";
    list.before(status);
    const counts = reader(status);

    function refreshCount() {
        counts.load(signal => request("/notifications/unread-count", { signal }), data => {
            count.textContent = byId("notification-count").textContent = data.unread_count;
            count.hidden = !data.unread_count;
        });
    }
    function mark(control, path) {
        run(control, status, async () => {
            await request("/notifications/" + path, { method: "PATCH" });
            if (byId("notifications-view").hidden) refreshCount();
            else refresh();
        });
    }
    function row(item) {
        const name = item.actor.username || "Traveler";
        const date = new Date(item.created_at).toLocaleString([], {
            month: "short", day: "numeric", hour: "numeric", minute: "2-digit"
        });
        const right = el("div", "notification-right");
        if (item.is_read) right.append(el("span", "notification-read-indicator", "✓"));
        else {
            const read = button("mark-read-button", "Mark read", () => mark(read, item.id + "/read"));
            right.append(el("span", "notification-unread-dot"), read);
        }
        return el("div", "notification-item " + (item.is_read ? "notification-read" : "notification-unread"),
            el("div", "notification-avatar", picture(item.actor.profile_picture, name, "notification-avatar-image",
                el("div", "notification-avatar-fallback", name[0].toUpperCase()))),
            el("div", "notification-content", el("p", "notification-message", el("strong", "", name),
                " ", verbs.get(item.type) || "sent you a notification"), el("span", "notification-time", date)), right);
    }
    function refresh() {
        refreshCount();
        reads.load(signal => request("/notifications/", { signal }), data => {
            list.replaceChildren(...data.map(row));
            if (!data.length) list.append(el("div", "notifications-empty-state",
                el("div", "notifications-empty-icon", "♡"), el("h3", "", "No notifications yet"),
                el("p", "", "When someone likes, comments on, or follows you, you'll see it here.")));
        });
    }
    byId("load-notifications-button").onclick = refresh;
    all.onclick = () => mark(all, "read-all");
    refreshCount();
    setInterval(() => { if (!document.hidden) refreshCount(); }, 10000);
    return { enter: refresh, leave: reads.cancel, refreshCount };
}
