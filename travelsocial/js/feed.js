import { request } from "./api.js?v=05-recovery";
import { deletePost, editPost } from "./posts.js?v=05-recovery";
import { postCard } from "./components/post-card.js?v=05-recovery";
import { button, byId, el } from "./utils/dom.js?v=05-recovery";

const pageSize = 10;

export function initFeed(navigate) {
    const feed = byId("feed");
    let controller;
    const pendingFollows = new Set();

    async function setFollowing(owner, following) {
        if (pendingFollows.has(owner)) return;
        pendingFollows.add(owner);
        try {
            await request("/users/" + owner + "/follow", { method: following ? "POST" : "DELETE" });
            refresh();
        } finally {
            pendingFollows.delete(owner);
        }
    }

    const actions = {
        edit: async item => { if (await editPost(item)) refresh(); },
        delete: async item => { if (await deletePost(item)) refresh(); }
    };
    function leave() {
        controller?.abort();
    }

    function refresh() {
        if (byId("home-view").hidden) return;
        leave();
        controller = new AbortController();
        const { signal } = controller;
        const seen = new Set();
        const context = { kind: "feed", actions, navigate, setFollowing };
        feed.replaceChildren();

        // Each section owns its offset and retry. Count server rows even when
        // a changing like count moves a previously seen post onto this page.
        function section(recommended) {
            const path = recommended ? "/posts/recommended" : "/posts/feed";
            const heading = el("h3", "", recommended ? "Recommended" : "Following");
            const cards = el("div", "feed-cards");
            const status = el("div", "feed-status");
            status.role = "status";
            const group = el("section", "feed-section", cards, status);
            feed.append(group);
            let skip = 0;
            let loading = false;
            async function load() {
                if (loading || signal.aborted) return;
                loading = true;
                status.textContent = recommended ? "Loading recommendations…" : "Loading posts…";
                try {
                    const first = skip === 0;
                    const url = path + "?limit=" + pageSize + "&skip=" + skip;
                    const [posts, viewer] = await Promise.all([
                        request(url, { signal }),
                        context.viewer ? null : request("/users/me", { signal })
                    ]);
                    if (signal.aborted) return;
                    if (viewer) context.viewer = viewer.id;
                    for (const data of posts) {
                        if (seen.has(data.Post.id)) continue;
                        cards.append(postCard(data, context));
                        seen.add(data.Post.id);
                    }
                    skip += posts.length;
                    if (cards.childElementCount && !heading.parentNode) group.prepend(heading);
                    status.replaceChildren();
                    if (posts.length === pageSize) {
                        status.append(button("feed-button", recommended ? "More recommendations" : "More posts", load));
                    } else if (first && !recommended) {
                        section(true);
                    } else if (!seen.size) {
                        status.append(el("p", "", "No posts yet. Discover travelers or share your first trip."),
                            button("feed-button", "Explore", () => navigate("explore")),
                            button("feed-button", "Create post", () => navigate("create")));
                    }
                    if (!cards.childElementCount && !status.childElementCount) group.remove();
                } catch (error) {
                    if (!signal.aborted) {
                        const message = recommended ? "Couldn’t load recommendations. " : "Couldn’t load posts. ";
                        status.replaceChildren(el("p", "", message + error.message), button("feed-button", "Retry", load));
                    }
                } finally {
                    loading = false;
                }
            }
            load();
        }
        section(false);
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
    return { enter: refresh, leave, setFollowing };
}
