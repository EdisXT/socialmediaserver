import { request } from "./api.js?v=08-profile";
import { postCard } from "./components/post-card.js?v=08-profile";
import { byId, el, reader } from "./utils/dom.js?v=08-profile";

export function initSaved(open) {
    const list = byId("saved-posts-container");
    const reads = reader(list);
    async function remove(id) {
        await request("/bookmarks/" + id, { method: "DELETE" });
        if (!byId("saved-view").hidden) refresh();
    }
    function refresh() {
        list.textContent = "Loading saved posts…";
        reads.load(signal => request("/bookmarks/", { signal }), posts => {
            list.replaceChildren(...posts.map(item => postCard(item, { kind: "saved", open, remove })));
            if (!posts.length) list.append(el("div", "saved-empty-state", el("h3", "", "No saved posts yet"),
                el("p", "", "Use the bookmark button to save a post.")));
        });
    }
    return { enter: refresh, leave: reads.cancel };
}
