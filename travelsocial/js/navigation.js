import { byId, el } from "./utils/dom.js?v=05-recovery";

export function initNavigation(routes, signedIn) {
    const menu = byId("mobile-more-menu");
    const more = byId("mobile-more-button");
    const buttons = document.querySelectorAll("[data-view]");
    const views = document.querySelectorAll("[data-view-name]");
    let active;

    function show(name, detail) {
        routes[active]?.leave?.();
        active = name;
        for (const view of views) {
            view.hidden = view.dataset.viewName !== name;
            if (!view.hidden) {
                view.tabIndex = -1;
                view.focus({ preventScroll: true });
            }
        }
        for (const control of buttons) {
            control.classList.toggle("active", control.dataset.view === name);
        }
        window.scrollTo(0, 0);
        routes[name]?.enter(detail);
    }

    function toggleMenu(open) {
        menu.hidden = !open;
        more.setAttribute("aria-expanded", String(open));
    }
    more.onclick = () => toggleMenu(menu.hidden);
    document.addEventListener("click", event => {
        if (!more.contains(event.target)) toggleMenu(false);
    });
    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && !menu.hidden) {
            toggleMenu(false);
            more.focus();
        }
    });

    function theme(dark) {
        document.body.classList.toggle("dark-mode", dark);
        const icon = dark ? "☀" : "☾";
        const label = dark ? "Light Mode" : "Dark Mode";
        byId("theme-toggle-button").replaceChildren(el("span", "sidebar-icon", icon), el("span", "", label));
        byId("mobile-theme-button").textContent = icon + " " + label;
    }
    theme(localStorage.getItem("vortex-theme") === "dark");
    for (const id of ["theme-toggle-button", "mobile-theme-button"]) {
        byId(id).onclick = () => {
            const dark = !document.body.classList.contains("dark-mode");
            localStorage.setItem("vortex-theme", dark ? "dark" : "light");
            theme(dark);
        };
    }
    document.querySelector(".sidebar").hidden = !signedIn;
    document.querySelector(".mobile-profile-toolbar").hidden = !signedIn;
    document.body.classList.toggle("signed-out", !signedIn);
    for (const control of buttons) control.onclick = () => show(control.dataset.view);
    show(signedIn ? "home" : "auth");
    return show;
}
