import { apiOrigin } from "./config.js";
import { session } from "./api.js";
import { initAuth } from "./auth.js";
import { initNavigation } from "./navigation.js";
import { initFeed } from "./feed.js";
import { initExplore } from "./explore.js";
import { initPosts } from "./posts.js";
import { initProfiles, initModal } from "./profiles.js";
import { initNotifications } from "./notifications.js";
import { initMessages } from "./messages.js";
import { initSaved } from "./saved.js";
import { button, byId } from "./utils/dom.js";

const views = ["home", "explore", "messages", "notifications", "profile", "saved", "create", "auth"];

async function fragment(name) {
    const response = await fetch("./views/" + name + ".html", { mode: "same-origin", redirect: "error" });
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

async function start() {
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
        initExplore(navigate);
        routes.home = initFeed(navigate);
        routes.profile = initProfiles(navigate, open);
        routes.saved = initSaved(open);
        routes.messages = initMessages(navigate);
        routes.notifications = initNotifications();
    }
    show = initNavigation(routes, signedIn);
    startup.remove();
}

start().catch(() => {
    const error = document.createElement("p");
    error.role = "alert";
    error.textContent = "Vortex could not load. Check your connection and try again. ";
    error.append(button("", "Reload", () => location.reload()));
    document.body.replaceChildren(error);
});
