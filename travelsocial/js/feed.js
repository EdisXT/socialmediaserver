import { request } from "./api.js";
import { deletePost, editPost } from "./posts.js";
import { postCard } from "./components/post-card.js";
import { byId, reader } from "./utils/dom.js";

export function initFeed(navigate) {
    const feed = byId("feed");
    const reads = reader(feed);
    const actions = {
        edit: async item => { if (await editPost(item)) refresh(); },
        delete: async item => { if (await deletePost(item)) refresh(); }
    };
    function refresh() {
        if (byId("home-view").hidden) return;
        feed.textContent = "Loading posts…";
        reads.load(signal => Promise.all([
            request("/users/me", { signal }), request("/posts/feed", { signal })
        ]), ([user, posts]) => {
            const context = { kind: "feed", viewer: user.id, actions, navigate };
            feed.replaceChildren(...posts.map(data => postCard(data, context)));
            if (!posts.length) feed.textContent = "No posts yet.";
        });
    }
    function closeMenus(event) {
        const wrapper = event.target.closest(".post-menu-wrapper");
        for (const menu of feed.querySelectorAll(".post-menu-dropdown:not([hidden])")) {
            if (event.type === "click" && wrapper?.contains(menu)) continue;
            menu.hidden = true;
            const toggle = menu.previousElementSibling;
            toggle.setAttribute("aria-expanded", "false");
            if (event.type === "keydown") toggle.focus();
        }
    }
    document.addEventListener("click", closeMenus);
    feed.onkeydown = event => { if (event.key === "Escape") closeMenus(event); };
    return { enter: refresh, leave: reads.cancel };
}
