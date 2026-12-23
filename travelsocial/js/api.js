import { apiOrigin, localMode } from "./config.js?v=05-recovery";
import { storeLocal } from "./local-media.js?v=05-recovery";

// Bind signed-in requests to this document. Another tab can change storage
// before its storage event reaches the old account's UI.
let documentToken;
function checkSession() {
    documentToken ??= session.token;
    if (session.token !== documentToken) throw new ApiError(401, "Session changed. Reload to continue.");
}

export const session = {
    get token() { return localStorage.getItem("token"); },
    login(token) {
        localStorage.setItem("token", token);
        location.reload();
    },
    expire() {
        sessionStorage.setItem("session-expired", "1");
        session.logout();
    },
    logout() {
        window.dispatchEvent(new Event("vortex-logout"));
        localStorage.removeItem("token");
        location.reload();
    }
};

export class ApiError extends Error {
    constructor(status, detail) {
        const message = Array.isArray(detail) ? detail.map(item => item.msg).join(". ") : detail;
        super(typeof message === "string" && message || "Request failed. Please try again.");
        this.status = status;
    }
}

export async function request(path, { method = "GET", body, anonymous = false, signal, expectedStatus } = {}) {
    const headers = {};
    if (!anonymous) {
        if (!session.token) throw new ApiError(401, "Please sign in.");
        checkSession();
        headers.Authorization = "Bearer " + documentToken;
    }
    if (body !== undefined && !(body instanceof URLSearchParams)) {
        headers["Content-Type"] = "application/json";
        body = JSON.stringify(body);
    }
    const response = await fetch(apiOrigin(location.origin) + path, {
        method, body, headers, signal, redirect: "error"
    });
    if (!anonymous) checkSession();
    if (response.status === 204 && !expectedStatus) return null;
    const data = await response.json().catch(() => { throw new ApiError(response.status); });
    if (!anonymous) checkSession();
    if (!response.ok) {
        if (!anonymous && response.status === 401 && headers.Authorization === "Bearer " + session.token) {
            session.expire();
        }
        throw new ApiError(response.status, data?.detail);
    }
    if (expectedStatus && response.status !== expectedStatus) throw new Error("Unexpected response");
    return data;
}

export const post = (path, body) => request(path, { method: "POST", body });

export async function uploadMedia(file) {
    if (localMode()) return storeLocal(file);
    const body = new FormData();
    body.append("file", file);
    body.append("upload_preset", "vortex_upload");
    const result = await fetch("https://api.cloudinary.com/v1_1/x1x2g1sa/image/upload", {
        method: "POST", body
    });
    if (!result.ok) throw new Error("Upload failed. Please try again.");
    const { secure_url } = await result.json();
    if (typeof secure_url !== "string" ||
        !secure_url.startsWith("https://res.cloudinary.com/x1x2g1sa/image/upload/") ||
        secure_url.includes("__vortex_photos__")) throw new Error("Invalid upload.");
    return secure_url;
}
