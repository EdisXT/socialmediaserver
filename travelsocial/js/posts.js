import { post, request, uploadMedia } from "./api.js";
import { uploadsEnabled } from "./config.js";
import { button, byId, el, submit } from "./utils/dom.js";

async function compressImage(file) {
    if (file.size <= 8 * 1024 * 1024) return file;
    const image = await createImageBitmap(file);
    const scale = Math.min(1, 2000 / Math.max(image.width, image.height));
    const canvas = el("canvas");
    canvas.width = image.width * scale;
    canvas.height = image.height * scale;
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    image.close();
    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.8));
    if (!blob) throw new Error("Image compression failed.");
    return new File([blob], file.name, { type: "image/jpeg" });
}

function initPreview(input) {
    const container = byId("image-preview-container");
    let urls = [];
    function refresh() {
        urls.forEach(url => URL.revokeObjectURL(url));
        urls = Array.from(input.files, file => URL.createObjectURL(file));
        container.replaceChildren();
        byId("image-preview-section").hidden = !urls.length;
        if (!urls.length) return;

        byId("image-preview-count").textContent = urls.length + (urls.length === 1 ? " photo ready" : " photos ready");
        const img = el("img", "create-preview-carousel-image");
        img.alt = "Selected trip photo";
        const carousel = el("div", "create-preview-carousel", img);
        const count = el("div", "create-preview-carousel-counter");
        let index = 0;
        function move(step) {
            index = (index + step + urls.length) % urls.length;
            img.src = urls[index];
            count.textContent = (index + 1) + " / " + urls.length;
        }
        if (urls.length > 1) carousel.append(
            button("create-preview-arrow create-preview-arrow-left", "‹", () => move(-1), "Previous photo"),
            button("create-preview-arrow create-preview-arrow-right", "›", () => move(1), "Next photo"), count
        );
        move(0);
        container.append(carousel);
    }
    input.onchange = refresh;
    byId("clear-images-button").onclick = () => {
        input.value = "";
        refresh();
    };
    return refresh;
}

export function initPosts(navigate) {
    const form = byId("create-post-form");
    const input = byId("post-image");
    const refresh = initPreview(input);
    const status = el("p");
    status.role = "status";
    form.querySelector(".create-details-panel").append(status);
    submit(form, status, async () => {
        const files = [...input.files];
        if (files.length && !uploadsEnabled()) {
            throw new Error("External uploads are disabled locally. Remove photos to publish a text post.");
        }
        const fields = ["title", "content", "country", "city", "trip_type", "start_date", "end_date"];
        const body = { published: true };
        for (const key of fields) body[key] = byId("post-" + key.replace("_", "-")).value || null;
        const tags = new Set(byId("post-tags").value.split(",").map(tag => tag.trim().toLowerCase()).filter(Boolean));
        status.textContent = files.length ? "Uploading photos…" : "Publishing…";
        const urls = await Promise.all(files.map(async file => uploadMedia(await compressImage(file))));
        const created = await post("/posts/", { ...body, image_url: urls[0] || null });
        form.reset();
        refresh();
        try {
            for (const url of urls) await post("/posts/" + created.id + "/images", { image_url: url });
            for (const name of tags) {
                const tag = await post("/tags/?name=" + encodeURIComponent(name));
                await post("/tags/attach", { post_id: created.id, tag_id: tag.id });
            }
        } catch {
            throw new Error("Trip published, but some photos or tags could not be attached. Check Home before posting again.");
        }
        status.textContent = "";
        if (!byId("create-post-view").hidden) navigate("home");
    });
}

export async function editPost(item) {
    const { title, content, country, city, trip_type, start_date, end_date, image_url, published } = item;
    const body = { title, content, country, city, trip_type, start_date, end_date, image_url, published };
    for (const key of ["title", "content", "country", "city"]) {
        const value = prompt("Edit " + (key === "content" ? "description" : key) + ":", body[key] || "");
        if (value === null) return false;
        body[key] = value || (["country", "city"].includes(key) ? null : "");
    }
    await request("/posts/" + item.id, { method: "PUT", body });
    return true;
}

export async function deletePost(item) {
    if (!confirm("Delete this post?")) return false;
    await request("/posts/" + item.id, { method: "DELETE" });
    return true;
}
