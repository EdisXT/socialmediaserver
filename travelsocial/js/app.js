import { apiOrigin } from "./config.js?v=04-live";
import { session } from "./api.js?v=04-live";
import { initAuth } from "./auth.js?v=04-live";
import { initNavigation } from "./navigation.js?v=04-live";
import { initFeed } from "./feed.js?v=04-live";
import { initExplore } from "./explore.js?v=04-live";
import { initPosts } from "./posts.js?v=04-live";
import { initProfiles, initModal } from "./profiles.js?v=04-live";
import { initNotifications } from "./notifications.js?v=04-live";
import { initMessages } from "./messages.js?v=04-live";
import { initSaved } from "./saved.js?v=04-live";
import { byId } from "./utils/dom.js?v=04-live";

const views = ["home", "explore", "messages", "notifications", "profile", "saved", "create", "auth"];

async function fragment(name) {
    const response = await fetch("./views/" + name + ".html", { mode: "same-origin", redirect: "error", cache: "no-cache" });
    if (!response.ok) throw new Error("Missing view");
    // Only these bundled, same-origin documents are parsed as markup.
    const parsed = new DOMParser().parseFromString(await response.text(), "text/html");
    const root = parsed.body.firstElementChild;
    const selector = name === "post-modal" ? "#profile-post-modal" : '[data-view-name="' + name + '"]';
    if (!root?.matches(selector) || parsed.body.childElementCount !== 1 || parsed.querySelector("script")) {
        throw new Error("Invalid view");
    }
    root.hidden = true;
    return root;
}

export async function start() {
    const startup = byId("startup");
    try {
        apiOrigin(location.origin);
    } catch (error) {
        startup.textContent = error.message;
        return;
    }
    const signedIn = Boolean(session.token);
    const sections = await Promise.all([...views, "post-modal"].map(fragment));
    document.body.append(sections.pop());
    startup.before(...sections);
    initAuth();
    for (const label of document.querySelectorAll(".photo-upload-button, .profile-picture-upload-button")) {
        label.tabIndex = 0;
        label.setAttribute("role", "button");
        label.onkeydown = event => {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                label.control.click();
            }
        };
    }
    const routes = {};
    let show;
    const navigate = (...args) => show(...args);
    if (signedIn) {
        const open = initModal();
        initPosts(navigate);
        routes.explore = initExplore(navigate);
        routes.home = initFeed(navigate);
        routes.profile = initProfiles(navigate, open, routes.home.setFollowing);
        routes.saved = initSaved(open);
        routes.notifications = initNotifications();
        routes.messages = initMessages(navigate, routes.notifications.refreshCount);
    }
    show = initNavigation(routes, signedIn);
    startup.remove();
}
