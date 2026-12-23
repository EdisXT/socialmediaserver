import { request } from "./api.js?v=05-recovery";
import { postCard, profileLink } from "./components/post-card.js?v=05-recovery";
import { button, byId, el, reader } from "./utils/dom.js?v=05-recovery";

export function initExplore(navigate) {
    function search(form, target, path, render, empty) {
        const results = byId(target);
        const reads = reader(results);
        function load() {
            results.textContent = "Searching…";
            reads.load(signal => request(path(), { signal }), data => {
                results.replaceChildren(...data.map(render));
                if (!data.length) results.textContent = empty;
            }, error => {
                results.replaceChildren(el("p", "", error.message), button("feed-button", "Retry", load));
            });
        }
        byId(form).onsubmit = event => {
            event.preventDefault();
            load();
        };
        return load;
    }
    const discover = search("explore-form", "explore-results", () => "/posts/?" + new URLSearchParams({
        search: byId("explore-search").value, sort: byId("explore-sort").value
    }), data => postCard(data, { kind: "explore", navigate }), "No trips found.");
    search("user-search-form", "user-search-results",
        () => "/users/search?query=" + encodeURIComponent(byId("user-search-input").value),
        user => {
            const link = profileLink(user, navigate);
            link.textContent = "View Profile";
            return el("div", "user-search-result", el("strong", "", user.username || "No username"), link);
        }, "No travelers found.");
    let opened = false;
    return {
        enter() {
            if (opened) return;
            opened = true;
            discover();
        }
    };
}
