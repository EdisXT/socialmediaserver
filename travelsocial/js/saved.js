import { request } from "./api.js?v=05-recovery";
import { postCard } from "./components/post-card.js?v=05-recovery";
import { byId, el, reader } from "./utils/dom.js?v=05-recovery";

export function initSaved(open) {
    const list = byId("saved-posts-container");
    const reads = reader(list);
    async function remove(id) {
        await request("/bookmarks/" + id, { method: "DELETE" });
        if (!byId("saved-view").hidden) refresh();
    }
    function refresh() {
        list.textContent = "Loading saved trips…";
        reads.load(signal => request("/bookmarks/", { signal }), posts => {
            list.replaceChildren(...posts.map(item => postCard(item, { kind: "saved", open, remove })));
            if (!posts.length) list.append(el("div", "saved-empty-state", el("h3", "", "No saved trips yet"),
                el("p", "", "Bookmark trips you want to come back to and they will appear here.")));
        });
    }
    return { enter: refresh, leave: reads.cancel };
}
