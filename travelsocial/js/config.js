export function apiOrigin(origin) {
    switch (origin) {
        case "http://localhost:5500":
        case "http://127.0.0.1:5500":
            return "http://127.0.0.1:8000";
        case "https://emberlylife.net":
        case "https://www.emberlylife.net":
            return "https://api.emberlylife.net";
        default:
            throw new Error("Configuration error. Open Vortex at http://127.0.0.1:5500 for local development.");
    }
}

export function uploadsEnabled() {
    return apiOrigin(location.origin) === "https://api.emberlylife.net";
}
