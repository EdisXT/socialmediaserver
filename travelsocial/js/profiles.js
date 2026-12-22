import { request, uploadMedia } from "./api.js?v=02-media";
import { photos, postPhoto } from "./components/post-card.js?v=02-media";
import { activate, avatar, button, byId, el, imageUrl, setImage, reader, run, submit } from "./utils/dom.js?v=02-media";

export function initModal() {
    const modal = byId("profile-post-modal");
    const close = byId("close-profile-post-modal");
    const title = byId("profile-post-modal-title");
    const media = byId("profile-post-modal-media");
    const prev = byId("profile-post-modal-prev");
    const next = byId("profile-post-modal-next");
    const counter = byId("profile-post-modal-counter");
    const reads = reader(title);
    const background = document.querySelectorAll(".sidebar, .app-main");
    let opener, urls, index;

    function move(delta) {
        prev.hidden = next.hidden = counter.hidden = urls.length < 2;
        media.replaceChildren();
        if (!urls.length) return;
        index = (index + delta + urls.length) % urls.length;
        media.append(postPhoto(urls[index], title.textContent, "modal-photo"));
        counter.textContent = (index + 1) + " / " + urls.length;
    }
    next.onclick = () => move(1);
    prev.onclick = () => move(-1);
    close.onclick = () => {
        reads.cancel();
        modal.hidden = true;
        background.forEach(node => { node.inert = false; });
        document.body.style.overflow = "";
        opener?.focus();
    };
    modal.querySelector(".profile-post-modal-backdrop").onclick = () => close.click();
    modal.onkeydown = event => {
        if (event.key === "Escape") close.click();
        if (event.key === "ArrowRight") move(1);
        if (event.key === "ArrowLeft") move(-1);
        if (event.key === "Tab") {
            const controls = modal.querySelectorAll("button:not([hidden]):enabled");
            const last = controls[controls.length - 1];
            if (event.target === (event.shiftKey ? close : last)) {
                event.preventDefault();
                (event.shiftKey ? last : close).focus();
            }
        }
    };
    return id => {
        opener = document.activeElement;
        background.forEach(node => { node.inert = true; });
        modal.hidden = false;
        document.body.style.overflow = "hidden";
        close.focus();
        urls = [];
        index = 0;
        move(0);
        title.textContent = "Loading trip…";
        for (const key of ["username", "story", "tags"]) {
            byId("profile-post-modal-" + key).replaceChildren();
        }
        reads.load(signal => request("/posts/" + id, { signal }), data => {
            const item = data.Post ?? data;
            title.textContent = item.title;
            byId("profile-post-modal-username").textContent = item.owner?.username || "User";
            byId("profile-post-modal-story").textContent = item.content;
            byId("profile-post-modal-tags").append(...(item.tags || []).map(tag => el("span", "", "#" + tag.name)));
            urls = photos(item);
            move(0);
        });
    };
}

function initEditor(refresh) {
    const editor = byId("profile-edit-card");
    const status = byId("edit-profile-message");
    const input = byId("edit-profile-picture");
    const preview = byId("profile-picture-preview");
    const remove = byId("remove-profile-picture-button");
    const edit = byId("open-edit-profile-button");
    let current, selected, temporary;

    function showPicture(src) {
        if (temporary) URL.revokeObjectURL(temporary);
        temporary = selected ? URL.createObjectURL(selected) : null;
        const url = temporary || imageUrl(src);
        preview.hidden = remove.hidden = !url;
        byId("profile-picture-placeholder").hidden = Boolean(url);
        setImage(preview, url, () => {
            preview.hidden = true;
            byId("profile-picture-placeholder").hidden = false;
        });
    }
    input.onchange = () => {
        const file = input.files[0];
        if (!file) return;
        if (!file.type.startsWith("image/")) {
            input.value = "";
            status.textContent = "Please choose an image file.";
            return;
        }
        selected = file;
        showPicture();
    };
    remove.onclick = () => {
        input.value = "";
        current = selected = null;
        showPicture();
    };
    edit.onclick = () => {
        editor.hidden = false;
        byId("edit-username").focus();
    };
    byId("cancel-edit-profile-button").onclick = () => {
        editor.hidden = true;
        edit.focus();
    };
    submit(byId("edit-profile-form"), status, async () => {
        status.textContent = "Saving profile...";
        const body = {
            username: byId("edit-username").value.trim(),
            bio: byId("edit-bio").value.trim(),
            home_country: byId("edit-home-country").value.trim()
        };
        if (selected) body.profile_picture = await uploadMedia(selected);
        else if (current === null) body.profile_picture = null;
        await request("/users/profile", { method: "PUT", body });
        refresh();
        status.textContent = "Profile updated successfully!";
    });
    return user => {
        byId("edit-username").value = user.username || "";
        byId("edit-bio").value = user.bio || "";
        byId("edit-home-country").value = user.home_country || "";
        input.value = "";
        selected = null;
        current = user.profile_picture;
        showPicture(current);
        edit.disabled = false;
    };
}

export function initProfiles(navigate, open) {
    const mine = byId("my-profile-container");
    const other = byId("profile-container");
    const trips = byId("profile-trips-container");
    const tripReads = reader(trips);
    let profileReads, active;
    const populate = initEditor(() => {
        if (active !== null) return;
        enter();
        byId("profile-edit-card").hidden = false;
    });

    function showUser(user) {
        if (active === null) {
            mine.replaceChildren(el("div", "my-profile-display",
                el("div", "my-profile-avatar", avatar(user, "my-profile-picture")),
                el("div", "my-profile-info", el("h3", "", user.username || "User"),
                    el("p", "", user.email), el("p", "", "Bio: " + (user.bio || "No bio yet")),
                    el("p", "", "Home country: " + (user.home_country || "Not set")))));
            populate(user);
        } else {
            const status = el("p");
            const follow = button("follow-button", user.is_following ? "Unfollow" : "Follow", () =>
                run(follow, status, async () => {
                    await request("/users/" + user.id + "/follow", { method: user.is_following ? "DELETE" : "POST" });
                    if (active === user.id) enter(user.id);
                }));
            other.replaceChildren(el("div", "profile-card", avatar(user, "traveler-profile-picture"),
                el("h3", "", user.username || "No username"), el("p", "", user.bio || "No bio yet."),
                el("p", "", "Home: " + (user.home_country || "Not set")),
                el("p", "", "Followers: ", el("strong", "", user.followers_count)),
                el("p", "", "Following: ", el("strong", "", user.following_count)), follow,
                button("message-user-button", "Message", () => navigate("messages", user)), status));
        }
        byId("profile-trips-section").hidden = false;
        trips.textContent = "Loading trips…";
        tripReads.load(signal => request("/posts/?user_id=" + user.id, { signal }), data => {
            trips.replaceChildren(...data.map(({ Post: item }) => {
                const cover = photos(item)[0];
                const card = el("div", "profile-trip-card", el("div", "profile-trip-image",
                    cover ? postPhoto(cover, item.title, "", true) : el("div", "profile-trip-no-image", "No image")),
                    el("div", "profile-trip-info", el("h4", "", item.title || "Untitled trip")));
                card.dataset.postId = item.id;
                activate(card, () => open(item.id));
                return card;
            }));
            if (!data.length) trips.append(el("div", "profile-trips-empty", "This traveler hasn't shared any trips yet."));
        });
    }
    function leave() {
        profileReads?.cancel();
        tripReads.cancel();
        active = undefined;
    }
    function enter(id = null) {
        leave();
        active = id;
        byId("my-profile-section").hidden = id !== null;
        byId("traveler-profile-section").hidden = id === null;
        byId("profile-edit-card").hidden = byId("profile-trips-section").hidden = true;
        byId("open-edit-profile-button").disabled = true;
        byId("edit-profile-message").textContent = "";
        const target = id === null ? mine : other;
        target.textContent = "Loading profile…";
        profileReads = reader(target);
        profileReads.load(signal => request(id === null ? "/users/me" : "/users/" + id + "/profile", { signal }), showUser);
    }
    return { enter, leave };
}
