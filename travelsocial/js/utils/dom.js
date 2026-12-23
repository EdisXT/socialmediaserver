import { localKey, localPhotoPrefix, readLocal } from "../local-media.js?v=05-recovery";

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
        const key = localKey(url);
        if (key) return key;
        if (url.pathname.startsWith(localPhotoPrefix)) return null;
        if (url.origin === location.origin || (url.protocol === "https:" && location.protocol === "https:")) {
            return url.href;
        }
    } catch {
        return null;
    }
    return null;
}

// A profile preview may change before a local read finishes.
const pending = new WeakMap();

export function setImage(img, src, missing) {
    pending.get(img)?.release?.();
    const generation = {};
    pending.set(img, generation);
    img.onload = null;
    img.removeAttribute("src");
    img.onerror = missing;
    if (!src) return;
    if (!src.startsWith(localPhotoPrefix)) {
        img.src = src;
        return;
    }
    readLocal(src).then(file => {
        if (pending.get(img) !== generation) return;
        if (!file) return missing();
        const blob = URL.createObjectURL(file);
        generation.release = () => {
            URL.revokeObjectURL(blob);
            generation.release = null;
        };
        img.onload = generation.release;
        img.onerror = () => { generation.release?.(); missing(); };
        img.src = blob;
    }).catch(() => {
        if (pending.get(img) === generation) missing();
    });
}

export function picture(url, alt, className = "", fallback = "No photo") {
    const src = imageUrl(url);
    if (!src) return fallback;
    const img = el("img", className);
    img.alt = alt || "Photo";
    setImage(img, src, () => img.replaceWith(typeof fallback === "function" ? fallback() : fallback));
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
    async function load(read, render, onError = error => { target.textContent = error.message; }) {
        cancel();
        current = new AbortController();
        const { signal } = current;
        try {
            const data = await read(signal);
            if (!signal.aborted) render(data);
        } catch (error) {
            if (!signal.aborted) onError(error);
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
