export const byId = id => document.getElementById(id);

export function el(tag, className = "", ...children) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...children.filter(child => child != null));
    return node;
}

export function button(className, text, action, label) {
    const node = el("button", className, text);
    node.type = "button";
    if (label) node.setAttribute("aria-label", label);
    node.addEventListener("click", action);
    return node;
}

export function imageUrl(value) {
    if (!value || typeof value !== "string") return null;
    try {
        const url = new URL(value, location.origin);
        if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) return null;
        if (url.origin === location.origin || (url.protocol === "https:" && location.protocol === "https:")) {
            return url.href;
        }
    } catch {
        return null;
    }
    return null;
}

export function picture(url, alt, className = "", fallback = "No photo") {
    const src = imageUrl(url);
    if (!src) return fallback;
    const img = el("img", className);
    img.alt = alt || "Photo";
    img.addEventListener("error", () => img.replaceWith(fallback), { once: true });
    img.src = src;
    return img;
}

export function avatar(user, prefix = "") {
    const initial = (user.username || "V").charAt(0).toUpperCase();
    return picture(user.profile_picture, user.username, prefix,
        prefix ? el("div", prefix + "-fallback", initial) : initial);
}

// A second read supersedes the first. Route changes can also cancel pending reads.
export function reader(target) {
    let current;
    function cancel() { current?.abort(); }
    async function load(read, render) {
        cancel();
        current = new AbortController();
        const { signal } = current;
        try {
            const data = await read(signal);
            if (!signal.aborted) render(data);
        } catch (error) {
            if (!signal.aborted) target.textContent = error.message;
        }
    }
    return { load, cancel };
}

// Lock one action through its asynchronous write, including keyboard submits.
export async function run(control, status, action) {
    if (control.disabled) return;
    control.disabled = true;
    status.textContent = "";
    try {
        await action();
    } catch (error) {
        status.textContent = error.message;
    } finally {
        control.disabled = false;
    }
}

export function submit(form, status, action) {
    form.addEventListener("submit", event => {
        event.preventDefault();
        run(form.querySelector('[type="submit"]'), status, action);
    });
}

export function activate(node, action) {
    node.tabIndex = 0;
    node.setAttribute("role", "button");
    node.addEventListener("click", action);
    node.addEventListener("keydown", event => {
        if (event.target === node && ["Enter", " "].includes(event.key)) {
            event.preventDefault();
            node.click();
        }
    });
}
