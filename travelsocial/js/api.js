import { apiOrigin, uploadsEnabled } from "./config.js";

export const session = {
    get token() { return localStorage.getItem("token"); },
    login(token) {
        localStorage.setItem("token", token);
        location.reload();
    },
    logout() {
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

export async function request(path, { method = "GET", body, anonymous = false, signal } = {}) {
    const headers = {};
    if (!anonymous) {
        if (!session.token) throw new ApiError(401, "Please sign in.");
        headers.Authorization = "Bearer " + session.token;
    }
    if (body !== undefined && !(body instanceof URLSearchParams)) {
        headers["Content-Type"] = "application/json";
        body = JSON.stringify(body);
    }
    const response = await fetch(apiOrigin(location.origin) + path, {
        method, body, headers, signal, redirect: "error"
    });
    if (response.status === 204) return null;
    const data = await response.json().catch(() => { throw new ApiError(response.status); });
    if (!response.ok) {
        if (!anonymous && response.status === 401 && headers.Authorization === "Bearer " + session.token) {
            session.logout();
        }
        throw new ApiError(response.status, data?.detail);
    }
    return data;
}

export const post = (path, body) => request(path, { method: "POST", body });

export async function uploadMedia(file) {
    if (!uploadsEnabled()) throw new Error("External uploads are disabled locally.");
    const body = new FormData();
    body.append("file", file);
    body.append("upload_preset", "vortex_upload");
    const result = await fetch("https://api.cloudinary.com/v1_1/x1x2g1sa/image/upload", {
        method: "POST", body
    });
    if (!result.ok) throw new Error("Upload failed. Please try again.");
    const { secure_url } = await result.json();
    if (!secure_url || new URL(secure_url).protocol !== "https:") throw new Error("Invalid upload.");
    return secure_url;
}
