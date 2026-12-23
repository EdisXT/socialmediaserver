import { localMode } from "../config.js?v=05-recovery";
import { localPhotoPrefix, storeLocal } from "../local-media.js?v=05-recovery";
import { post, request } from "../api.js?v=05-recovery";
import { activate, button, el, imageUrl, picture, reader, run, submit } from "../utils/dom.js?v=05-recovery";

export function photos(item) {
    const urls = [...(item.images || []).map(image => image.image_url), ...(item.image_urls || []), item.image_url];
    return [...new Set(urls.map(imageUrl).filter(Boolean))];
}

// A missing development copy is different from a post with no photo.
// Linking a file writes only to this browser, never to the post or the CDN.
export function postPhoto(url, title, className = "", thumbnail = false) {
    if (!localMode() || !url?.startsWith(localPhotoPrefix)) return picture(url, title, className);
    return picture(url, title, className, () => {
        const panel = el("div", "local-photo-missing");
        const message = el("span", "", "Photo unavailable locally");
        panel.append(message);
        if (thumbnail) panel.append(el("small", "", "Open to select a local copy"));
        else {
            const picker = el("input");
            picker.type = "file";
            picker.hidden = true;
            picker.accept = "image/jpeg,image/png,image/webp,image/gif,image/avif";
            const choose = button("", "Use local copy", () => picker.click());
            picker.onchange = () => run(choose, message, async () => {
                const file = picker.files[0];
                if (!file) return;
                await storeLocal(file, url);
                for (const node of document.querySelectorAll("[data-local-photo]")) {
                    if (node.dataset.localPhoto === url) node.showCopy();
                }
            });
            panel.append(picker, choose);
        }
        panel.dataset.localPhoto = url;
        panel.showCopy = () => panel.replaceWith(postPhoto(url, title, className, thumbnail));
        return panel;
    });
}

export function profileLink(user, navigate, className = "") {
    const link = button("view-profile-button " + className, user.username || "User",
        () => navigate("profile", user.id));
    link.dataset.userId = user.id;
    return link;
}

function carousel(item, urls) {
    const frame = el("div", "carousel-image-container");
    const counter = el("div", "carousel-counter");
    frame.append(postPhoto(urls[0], item.title, "carousel-image"));
    let index = 0;
    function move(step) {
        index = (index + step + urls.length) % urls.length;
        frame.firstChild.replaceWith(postPhoto(urls[index], item.title, "carousel-image"));
        counter.textContent = (index + 1) + " / " + urls.length;
    }
    if (urls.length > 1) {
        counter.textContent = "1 / " + urls.length;
        frame.append(
            button("carousel-left", "❮", () => move(-1), "Previous photo"),
            button("carousel-right", "❯", () => move(1), "Next photo"),
            counter
        );
    }
    return el("div", "post-carousel", frame);
}

function comments(item, count, context, status) {
    const list = el("div", "comments-container");
    const reads = reader(list);
    const label = button("comments-button view-comments-button", "", load);
    function update() {
        label.textContent = "View all " + count + (count === 1 ? " comment" : " comments");
    }
    update();
    function row(comment) {
        const node = el("div", "comment", el("div", "comment-content",
            profileLink(comment.owner, context.navigate, "comment-username"),
            el("span", "comment-text", comment.content)));
        if (context.viewer === comment.owner.id) {
            const remove = button("delete-comment-button", "×", () => run(remove, status, async () => {
                await request("/comments/" + comment.id, { method: "DELETE" });
                count--;
                update();
                load();
            }), "Delete comment");
            node.append(remove);
        }
        return node;
    }
    function load() {
        return reads.load(signal => request("/comments/post/" + item.id, { signal }), data => {
            list.replaceChildren(...data.map(row));
            if (!data.length) list.append(el("p", "no-comments", "No comments yet."));
        });
    }
    const input = el("input", "comment-input");
    input.placeholder = "Add a comment...";
    input.required = true;
    const send = el("button", "", "Post");
    send.type = "submit";
    const form = el("form", "comment-form", input, send);
    submit(form, status, async () => {
        const content = input.value.trim();
        if (!content) return;
        await post("/comments/", { post_id: item.id, content });
        if (input.value.trim() === content) input.value = "";
        count++;
        update();
        await load();
    });
    return { label, list, form, load };
}

function feedCard(card, item, urls, data, author, context) {
    const header = el("div", "post-header", el("div", "post-user",
        el("div", "post-avatar", (author.username || "U")[0].toUpperCase()),
        el("div", "post-user-info", profileLink(author, context.navigate, "post-username"))));
    const status = el("div", "action-status");
    status.role = "status";
    if (context.viewer === author.id) {
        const menu = el("div", "post-menu-dropdown");
        const toggle = button("post-menu-button", "•••", () => setOpen(menu.hidden), "Post options");
        function setOpen(open) {
            menu.hidden = !open;
            toggle.setAttribute("aria-expanded", String(open));
        }
        setOpen(false);
        for (const [name, action] of Object.entries(context.actions)) {
            const option = button("post-menu-" + name, name === "edit" ? "Edit post" : "Delete post", () => {
                setOpen(false);
                run(toggle, status, () => action(item));
            });
            menu.append(option);
        }
        header.append(el("div", "post-menu-wrapper", toggle, menu));
    } else {
        const following = data.is_following_owner;
        const follow = button("feed-button feed-follow", following ? "Unfollow" : "Follow", () =>
            run(follow, status, () => context.setFollowing(author.id, !following)));
        header.append(follow);
    }
    card.append(header);
    if (urls.length) card.append(carousel(item, urls));

    const thread = comments(item, data.comments_count, context, status);
    const total = el("p", "like-count");
    const like = button("like-button post-action-button", "", () => run(like, status, async () => {
        const dir = data.is_liked ? 0 : 1;
        await post("/likes/", { post_id: item.id, dir });
        data.is_liked = Boolean(dir);
        data.votes += dir ? 1 : -1;
        update();
    }), "Like post");
    const save = button("bookmark-button post-action-button", "", () => run(save, status, async () => {
        if (data.is_bookmarked) await request("/bookmarks/" + item.id, { method: "DELETE" });
        else await post("/bookmarks/", { post_id: item.id });
        data.is_bookmarked = !data.is_bookmarked;
        update();
    }), "Bookmark post");
    function update() {
        like.textContent = data.is_liked ? "♥" : "♡";
        save.textContent = data.is_bookmarked ? "▰" : "▱";
        like.setAttribute("aria-pressed", String(data.is_liked));
        save.setAttribute("aria-pressed", String(data.is_bookmarked));
        total.textContent = data.votes + " likes";
    }
    update();
    card.append(el("div", "post-actions", el("div", "post-actions-left", like,
        button("comments-button post-action-button", "◯", thread.load, "View comments")), save),
        el("div", "post-body", total,
            el("div", "post-caption", profileLink(author, context.navigate, "caption-username"),
                el("span", "", item.content)),
            el("h3", "post-title", item.title),
            item.tags?.length ? el("div", "post-tags", ...item.tags.map(tag => el("span", "post-tag", "#" + tag.name))) : null,
            thread.label, thread.list, status), thread.form);
}

// Saved returns bare posts. Feed and search return Post plus viewer-specific counters.
export function postCard(data, context) {
    const item = data.Post ?? data;
    const urls = photos(item);
    const title = item.title || "Untitled trip";
    const card = el("article");
    card.dataset.postId = item.id;
    if (context.kind === "feed") {
        card.className = "vortex-post";
        feedCard(card, item, urls, data, item.owner, context);
    } else if (context.kind === "saved") {
        card.className = "saved-post-card";
        const status = el("p");
        const remove = button("saved-remove-button", "▰", event => {
            event.stopPropagation();
            run(remove, status, () => context.remove(item.id));
        }, "Remove bookmark");
        card.append(urls.length ? el("div", "saved-post-image-wrapper", postPhoto(urls[0], title, "saved-post-image", true))
            : el("div", "saved-post-no-image", "No photo"),
            el("div", "saved-post-content", el("div", "saved-post-top", el("h3", "", title), remove),
                el("p", "saved-post-story", item.content), status));
        activate(card, () => context.open(item.id));
    } else {
        card.append(profileLink(item.owner, context.navigate), el("h3", "", title),
            urls.length ? postPhoto(urls[0], title, "explore-photo") : null,
            el("p", "", item.content),
            item.trip_type && el("p", "", "Trip type: " + item.trip_type),
            el("p", "", data.votes + " likes"), el("p", "", data.comments_count + " comments"));
    }
    return card;
}
