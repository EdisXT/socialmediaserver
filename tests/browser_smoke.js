// Loaded by browser_smoke.py in an isolated profile, before the single app entry.
(() => {
    const width = Number(document.currentScript.dataset.width);
    const local = window.fetch.bind(window);
    const calls = [];
    const unsafe = 'traveler <img src=x onerror="window.injected=1">';
    const $ = selector => document.querySelector(selector);
    let finished = false;
    function finish(result) {
        if (finished) return;
        finished = true;
        local("/__result", { method: "POST", body: result });
    }
    window.onerror = (message, file, line) => finish("Browser error " + file.split("?")[0] + ":" + line);
    window.onunhandledrejection = () => finish("Unhandled rejection");
    console.error = () => finish("Console error");
    window.fetch = async (url, options = {}) => {
        const { origin, pathname, search } = new URL(url, location.href);
        if (origin === location.origin) {
            if (!sessionStorage.phase && pathname === "/views/home.html") return new Response("", { status: 503 });
            return local(url, options);
        }
        if (origin === "https://api.cloudinary.com" && window.mockUploads) {
            assert(options.body.get("file") instanceof File && options.body.has("upload_preset"), "upload payload");
            calls.push("upload");
            return Response.json({ secure_url: "https://example.invalid/photo" + calls.length });
        }
        assert(origin === "http://127.0.0.1:8000", "API escaped loopback");
        calls.push(options.method + " " + pathname);
        if (search === "?query=error") return Response.json({ detail: unsafe }, { status: 400 });
        const response = await local("/__api" + pathname + search, options);
        if (pathname === "/posts/feed" && response.ok) {
            const rows = await response.json();
            for (const { Post } of rows) {
                Post.images.forEach((image, i) => { image.image_url = "/images/auth-background.jpg?" + i; });
                Post.image_url = "javascript:alert(1)";
            }
            return Response.json(rows);
        }
        return response;
    };
    const count = name => calls.filter(call => call === name).length;
    const click = selector => $(selector).click();
    const fill = (selector, value) => { $(selector).value = value; };
    const submit = selector => $(selector).requestSubmit();
    function assert(ok, reason) { if (!ok) throw new Error(reason); }
    async function wait(selector, condition = () => true) {
        for (let i = 0; i < 200; i++) {
            const node = $(selector);
            if (node && condition(node)) return node;
            await new Promise(resolve => setTimeout(resolve, 25));
        }
        throw new Error("Timeout " + selector);
    }
    const contains = (selector, value) => wait(selector, node => node.textContent.includes(value));
    function files(selector, number) {
        const data = new DataTransfer();
        const canvas = document.createElement("canvas");
        const bytes = Uint8Array.from(atob(canvas.toDataURL().split(",")[1]), c => c.charCodeAt(0));
        for (let i = 0; i < number; i++) data.items.add(new File([bytes], i + ".png", { type: "image/png" }));
        $(selector).files = data.files;
        $(selector).dispatchEvent(new Event("change"));
    }
    const go = name => click('.sidebar [data-view="' + name + '"]');
    async function check() {
        if (!sessionStorage.phase) {
            await wait('[role="alert"] button');
            assert(!$(".app-view") && !calls.length, "Partial initialization");
            sessionStorage.phase = "auth";
            click('[role="alert"] button');
            return;
        }
        await wait(".app-view:not([hidden])");
        assert((innerWidth <= 768) === (width <= 768), "Wrong viewport " + innerWidth);
        assert([...document.styleSheets].length >= 11, "Missing CSS");
        const ids = [...document.querySelectorAll("[id]")].map(node => node.id);
        assert(new Set(ids).size === ids.length && document.querySelectorAll(".app-view").length === 8, "view IDs");
        if (sessionStorage.phase === "logout") {
            assert(!localStorage.token && !calls.length && !$("#auth-view").hidden, "Logout");
            return finish("passed");
        }
        if (sessionStorage.phase === "auth") {
            assert(!calls.length, "Signed out API calls");
            click("#show-register-button");
            fill("#register-email", "local@example.com");
            fill("#register-username", "local");
            fill("#register-password", "password123");
            submit("#register-form");
            await contains("#register-message", "Account created");
            click("#show-login-button");
            fill("#email", "local@example.com");
            fill("#password", "password123");
            submit("#login-form");
            await wait("#resend-verification-button:not([hidden])");
            click("#resend-verification-button");
            await contains("#login-message", "Verification email sent");
            assert(count("POST /resend-verification") === 1 && count("POST /users/") === 1, "Auth writes");
            sessionStorage.phase = "app";
            fill("#email", "hello@example.com");
            submit("#login-form");
            return;
        }
        await contains("#feed", "No posts");
        assert(!count("GET /messages/conversations"), "Hidden inbox fetch");
        click("#theme-toggle-button");
        assert(document.body.classList.contains("dark-mode"), "Dark mode");
        go("create");
        fill("#post-title", unsafe);
        fill("#post-content", unsafe);
        fill("#post-city", "Oakland");
        fill("#post-country", "US");
        fill("#post-tags", "hike, trail");
        fill("#post-start-date", "2026-01-01");
        fill("#post-end-date", "2026-01-03");
        fill("#post-trip-type", "Adventure");
        files("#post-image", 2);
        click(".create-preview-arrow-right");
        await contains(".create-preview-carousel-counter", "2 / 2");
        click("#clear-images-button");
        assert($("#image-preview-section").hidden, "Clear previews");
        files("#post-image", 2);
        submit("#create-post-form");
        await contains(".create-details-panel", "disabled locally");
        window.mockUploads = true;
        submit("#create-post-form");
        submit("#create-post-form");
        await contains(".post-title", unsafe);
        assert(count("POST /posts/") === 1 && count("upload") === 2 && count("POST /tags/attach") === 2, "Post writes");
        click(".carousel-right");
        await contains(".carousel-counter", "2 / 2");
        click(".like-button");
        await contains(".like-count", "1 likes");
        assert(count("POST /likes/") === 1, "Like writes");
        click(".like-button");
        await contains(".like-count", "0 likes");
        assert(count("POST /likes/") === 2, "Unlike writes");
        fill(".comment-input", unsafe);
        submit(".comment-form");
        await contains(".comment-text", unsafe);
        click(".delete-comment-button");
        await wait(".no-comments");
        click(".bookmark-button");
        await contains(".bookmark-button", "▰");
        go("saved");
        await contains(".saved-post-card", unsafe);
        $(".saved-post-card").focus();
        $(".saved-post-card").dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
        await contains("#profile-post-modal-title", unsafe);
        $("#close-profile-post-modal").dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
        assert($("#profile-post-modal").hidden && document.activeElement === $(".saved-post-card"), "Keyboard close");
        click(".saved-remove-button");
        await wait(".saved-empty-state");
        go("profile");
        await wait(".profile-trip-card");
        click("#open-edit-profile-button");
        fill("#edit-bio", unsafe);
        files("#edit-profile-picture", 1);
        submit("#edit-profile-form");
        await contains("#my-profile-container", unsafe);
        assert(count("upload") === 3, "Avatar upload");
        go("explore");
        fill("#explore-search", "no results");
        submit("#explore-form");
        await contains("#explore-results", "No trips found");
        fill("#explore-search", "#hike");
        submit("#explore-form");
        await contains("#explore-results", unsafe);
        fill("#user-search-input", "error");
        submit("#user-search-form");
        await contains("#user-search-results", unsafe);
        assert(!$("#user-search-results img"), "Injected API error");
        fill("#user-search-input", "traveler");
        submit("#user-search-form");
        await contains(".user-search-result", unsafe);
        click(".user-search-result button");
        await contains(".profile-card", unsafe);
        click(".follow-button");
        await contains(".follow-button", "Unfollow");
        click(".follow-button");
        await contains(".follow-button", "Follow");
        click(".message-user-button");
        await wait(".new-messages-divider");
        await contains(".received .message-text", unsafe);
        assert(count("GET /messages/2") === 1, "Duplicate profile history");
        fill("#message-input", unsafe);
        submit("#message-form");
        submit("#message-form");
        await contains(".sent .message-text", unsafe);
        assert(count("POST /messages/") === 1, "Message writes");
        await contains(".conversation-preview", unsafe);
        fill("#conversation-search-input", "no results");
        $("#conversation-search-input").dispatchEvent(new Event("input"));
        await contains("#conversations-container", "No matching");
        fill("#conversation-search-input", "");
        $("#conversation-search-input").dispatchEvent(new Event("input"));
        if (innerWidth <= 768) {
            assert($(".mobile-conversation-open"), "Mobile chat");
            click("#mobile-messages-back-button");
            assert(!$(".mobile-conversation-open"), "Mobile back");
            click("#mobile-more-button");
            click('#mobile-more-menu [data-view="notifications"]');
        } else go("notifications");
        await contains(".notification-item", unsafe);
        assert(count("GET /notifications/") === 1, "Duplicate notification fetch");
        click(".mark-read-button");
        await wait(".notification-read-indicator");
        click("#mark-all-read-button");
        await wait("#mark-all-read-button:enabled");
        assert(!window.injected && !$('img[src="x"], img[src^="javascript:"]'), "Unsafe content");
        go("home");
        await wait(".post-menu-button");
        window.prompt = (label, previous) => label.includes("title") ? "Updated" : previous;
        click(".post-menu-button");
        click(".post-menu-edit");
        await contains(".post-title", "Updated");
        assert($(".post-location").textContent === "Oakland, US", "Location after edit");
        window.confirm = () => true;
        click(".post-menu-button");
        click(".post-menu-delete");
        await contains("#feed", "No posts");
        assert(count("PUT /posts/1") === 1 && count("DELETE /posts/1") === 1, "Owner writes");
        fill("#post-title", "No photos");
        fill("#post-content", "Text only");
        go("create");
        submit("#create-post-form");
        await contains(".post-title", "No photos");
        assert(!$(".carousel-image") && count("upload") === 3, "Text-only trip");
        go("profile");
        await wait(".profile-trip-card");
        click(".profile-trip-card");
        await contains("#profile-post-modal-title", "No photos");
        click("#close-profile-post-modal");
        click("#theme-toggle-button");
        sessionStorage.phase = "logout";
        click("#sidebar-logout-button");
    }
    window.addEventListener("load", () => check().catch(error => finish(error.message)));
})();
