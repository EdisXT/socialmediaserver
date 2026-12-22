import { request } from "./api.js?v=02-media";
import { postCard, profileLink } from "./components/post-card.js?v=02-media";
import { byId, el, reader } from "./utils/dom.js?v=02-media";

export function initExplore(navigate) {
    function search(form, target, path, render, empty) {
        const results = byId(target);
        const reads = reader(results);
        byId(form).onsubmit = event => {
            event.preventDefault();
            results.textContent = "Searching…";
            reads.load(signal => request(path(), { signal }), data => {
                results.replaceChildren(...data.map(render));
                if (!data.length) results.textContent = empty;
            });
        };
    }
    search("explore-form", "explore-results", () => "/posts/?" + new URLSearchParams({
        search: byId("explore-search").value, sort: byId("explore-sort").value
    }), data => postCard(data, { kind: "explore", navigate }), "No trips found.");
    search("user-search-form", "user-search-results",
        () => "/users/search?query=" + encodeURIComponent(byId("user-search-input").value),
        user => {
            const link = profileLink(user, navigate);
            link.textContent = "View Profile";
            return el("div", "user-search-result", el("strong", "", user.username || "No username"), link);
        }, "No travelers found.");
}
