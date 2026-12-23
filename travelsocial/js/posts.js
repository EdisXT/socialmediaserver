import { post, request, uploadMedia } from "./api.js?v=05-recovery";
import { localMode } from "./config.js?v=05-recovery";
import { button, byId, el, submit } from "./utils/dom.js?v=05-recovery";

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
    const remove = byId("remove-image-button");
    let urls = [];
    let index = 0;
    function refresh(initial = 0) {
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
        index = Math.min(initial, urls.length - 1);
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
    input.onchange = () => refresh();
    remove.onclick = () => {
        const keep = new DataTransfer();
        Array.from(input.files).forEach((file, i) => {
            if (i !== index) keep.items.add(file);
        });
        input.files = keep.files;
        refresh(index);
        if (!input.files.length) byId("select-photos").focus();
    };
    byId("clear-images-button").onclick = () => {
        input.value = "";
        refresh();
        byId("select-photos").focus();
    };
    return refresh;
}

export function initPosts(navigate) {
    const form = byId("create-post-form");
    const input = byId("post-image");
    const refresh = initPreview(input);
    if (localMode()) {
        byId("photo-hint").textContent = "Optional. Test photos stay in this browser on this local site.";
    }
    const status = byId("create-status");
    submit(form, status, async () => {
        const files = [...input.files];
        const body = {
            title: byId("post-title").value,
            content: byId("post-content").value,
            trip_type: byId("post-trip-type").value.trim() || null,
            published: true
        };
        const tags = new Set(byId("post-tags").value.split(",").map(tag => tag.trim().toLowerCase()).filter(Boolean));
        status.textContent = files.length ? "Saving photos…" : "Publishing…";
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
    const title = prompt("Edit title:", item.title);
    if (title === null) return false;
    const content = prompt("Edit description:", item.content);
    if (content === null) return false;
    // Leave the current media, trip type and publication state on the server.
    await request("/posts/" + item.id, { method: "PUT", body: { title, content } });
    return true;
}

export async function deletePost(item) {
    if (!confirm("Delete this post?")) return false;
    await request("/posts/" + item.id, { method: "DELETE" });
    return true;
}
