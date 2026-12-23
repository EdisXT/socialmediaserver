import { localMode } from "./config.js?v=05-recovery";

// These paths are Cache Storage keys only. Never request them over HTTP.
export const localPhotoPrefix = "/__vortex_photos__/";
const namespace = "vortex-local-photos-v1";
const raster = /^image\/(jpeg|png|webp|gif|avif)$/;

function validKey(key) {
    if (!localMode() || !key.startsWith(localPhotoPrefix)) return false;
    const url = new URL(key, location.origin);
    return url.origin === location.origin && url.pathname === key;
}

export function localKey(url) {
    if (!localMode() || url.username || url.password) return null;
    if (url.origin === location.origin && url.pathname.startsWith(localPhotoPrefix)) return url.pathname;
    // Old posts contain public delivery URLs. Resolve a local copy without
    // contacting the CDN or putting the remote address into an image src.
    if (url.origin === "https://res.cloudinary.com" &&
        /^\/x1x2g1sa\/image\/upload\/(?:[\w.-]+\/)*[\w.-]+\.(?:jpe?g|png|webp|gif|avif)$/i.test(url.pathname)) {
        return localPhotoPrefix + "mirror" + url.pathname;
    }
    // Local seed records also use the reserved example.com host.
    if (url.origin === "https://example.com" && /^\/[\w./-]+$/.test(url.pathname)) {
        return localPhotoPrefix + "example" + url.pathname;
    }
    return null;
}

export async function storeLocal(file, key = localPhotoPrefix + crypto.randomUUID()) {
    if (!validKey(key)) throw new Error("Local photos unavailable.");
    if (!raster.test(file?.type)) throw new Error("Choose a JPEG, PNG, WebP, GIF or AVIF photo.");
    try {
        const bitmap = await createImageBitmap(file);
        bitmap.close();
    } catch {
        throw new Error("This photo could not be decoded. Please choose another file.");
    }
    try {
        const cache = await caches.open(namespace);
        await cache.put(key, new Response(file));
    } catch {
        throw new Error("Cannot save the photo. Check browser site storage and available space.");
    }
    return key;
}

// Only blobs created here are usable. Never accept a blob: or data: URL from a post.
export async function readLocal(key) {
    if (!validKey(key)) return null;
    const cache = await caches.open(namespace);
    const response = await cache.match(key);
    if (!response) return null;
    const file = await response.blob();
    return raster.test(file.type) ? file : null;
}
