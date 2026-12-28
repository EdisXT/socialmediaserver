// Loaded by browser_smoke.py in an isolated profile, before the single app entry.
(() => {
    const width = Number(document.currentScript.dataset.width);
    // Exercise the disconnected REST fallback. Live browser tests use real sockets.
    window.WebSocket = undefined;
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
    window.addEventListener("securitypolicyviolation", () => finish("Unexpected external resource"));
    window.onerror = (message, file, line) => finish("Browser error " + file.split("?")[0] + ":" + line);
    window.onunhandledrejection = () => finish("Unhandled rejection");
    console.error = () => finish("Console error");
    window.fetch = async (url, options = {}) => {
        const { origin, pathname, search } = new URL(url, location.href);
        if (origin === location.origin) {
            if (sessionStorage.phase === "fragment" && pathname === "/views/home.html") return new Response("", { status: 503 });
            return local(url, options);
        }
        assert(origin === "http://127.0.0.1:8000", "API escaped loopback");
        if (pathname === "/users/" && JSON.parse(options.body).username === "rejected") {
            return Response.json({ detail: unsafe + "x".repeat(200) }, { status: 409 });
        }
        calls.push(options.method + " " + pathname);
        if (pathname === "/users/profile" && options.method === "PUT") {
            assert(!("email" in JSON.parse(options.body)), "Profile update included email");
        }
        if (pathname === "/forgot-password" || pathname === "/reset-password") {
            assert(!search && !options.headers.Authorization, "Recovery must be anonymous");
        }
        if ((options.method === "POST" && pathname === "/posts/") ||
            (options.method === "PUT" && pathname.startsWith("/posts/"))) {
            const payload = JSON.parse(options.body);
            if (options.method === "PUT") {
                assert(Object.keys(payload).sort().join(",") === "content,title", "Edit rewrites untouched fields");
            }
            for (const key of ["country", "city", "start_date", "end_date"]) {
                assert(!(key in payload), "Retired field sent: " + key);
            }
        }
        if (sessionStorage.phase === "app") {
            if ((pathname === "/posts/feed" && count("GET /posts/feed") === 1) ||
                (pathname === "/posts/recommended" && count("GET /posts/recommended") === 1)) {
                return Response.json({ detail: unsafe }, { status: 503 });
            }
            if (pathname === "/posts/recommended" && count("GET /posts/recommended") === 2) {
                return Response.json([]);
            }
        }
        if (search === "?query=error") return Response.json({ detail: unsafe }, { status: 400 });
        const response = await local("/__api" + pathname + search, options);
        if (options.method === "GET" && response.ok &&
            (pathname.startsWith("/posts/") || pathname === "/bookmarks/")) {
            const rows = await response.json();
            for (const row of Array.isArray(rows) ? rows : [rows]) {
                const item = row.Post ?? row;
                item.images?.push({ image_url: 'javascript:alert(1)" onerror="window.injected=1' });
                item.country = "Hidden historic country";
                item.city = "Hidden historic city";
                item.start_date = "2005-01-01";
                item.end_date = "2005-01-02";
            }
            if (pathname === "/posts/recommended" && search.includes("skip=10")) {
                // A previously displayed post shifts onto page two after re-ranking.
                rows.push({ ...rows[0], Post: { ...rows[0].Post, id: 900 } });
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
        throw new Error("Timeout " + selector + " after " + calls.at(-1));
    }
    const contains = (selector, value) => wait(selector, node => node.textContent.includes(value));
    const loaded = (selector, width = 32) => wait(selector, img =>
        img.complete && img.naturalWidth === width && img.src.startsWith("blob:"));
    function swipe(selector, dx, dy = 0, cancel = false) {
        const target = $(selector);
        const point = (x, y) => new Touch({ identifier: 1, target, clientX: 120 + x, clientY: 100 + y });
        function send(type, touch, active) {
            const event = new TouchEvent(type, { bubbles: true, cancelable: true,
                touches: active ? [touch] : [], changedTouches: [touch] });
            target.dispatchEvent(event);
            return event.defaultPrevented;
        }
        send("touchstart", point(0, 0), true);
        const end = point(dx, dy);
        assert(!send("touchmove", end, true), "Native scrolling blocked");
        return send(cancel ? "touchcancel" : "touchend", end, false);
    }
    async function checkSwipe(selector) {
        const media = $(selector).parentElement;
        assert(getComputedStyle(media).touchAction.includes("pan-y"), "Missing vertical scroll support");
        assert(!swipe(selector, 45, 95) && !swipe(selector, 10) && !swipe(selector, -80, 0, true),
            "Scroll, tap or cancelled swipe consumed");
        await loaded(selector);
        assert(swipe(selector, -80, 6), "Left swipe did not suppress accidental click");
        await loaded(selector, 33);
        assert(swipe(selector, 80), "Right swipe ignored");
        await loaded(selector);
    }
    function checkExploreIcon() {
        const icon = $('.nav-button[data-view="explore"] .nav-icon');
        const svg = icon.querySelector("svg");
        const peer = $('.nav-button[data-view="home"] .nav-icon');
        assert(svg.clientHeight === peer.clientHeight && svg.clientWidth === svg.clientHeight,
            "Explore icon size");
        const { left, width } = icon.getBoundingClientRect();
        const bounds = svg.getBoundingClientRect();
        assert(Math.abs(left + width / 2 - bounds.left - bounds.width / 2) < 1 &&
            getComputedStyle(svg).stroke === getComputedStyle(icon).color, "Explore icon alignment or color");
    }
    function files(selector, number) {
        const data = new DataTransfer();
        const canvas = document.createElement("canvas");
        for (let i = 0; i < number; i++) {
            canvas.width = 32 + i;
            const bytes = Uint8Array.from(atob(canvas.toDataURL().split(",")[1]), c => c.charCodeAt(0));
            data.items.add(new File([bytes], i + ".png", { type: "image/png" }));
        }
        $(selector).files = data.files;
        $(selector).dispatchEvent(new Event("change"));
    }
    const go = name => click('.sidebar [data-view="' + name + '"]');
    function checkAuth(form) {
        const photo = $(".auth-visual");
        assert(photo.childElementCount === 0 && !photo.textContent.trim() &&
            photo.getAttribute("aria-hidden") === "true", "Landscape must be decorative");
        assert(Boolean(photo.offsetWidth) === (width >= 768), "Landscape breakpoint");
        assert(!document.body.innerText.includes("Vortex"), "Unexpected branding");
        assert([...document.querySelectorAll("#auth-view [hidden]")].every(node => !node.getClientRects().length),
            "Hidden authentication controls must stay hidden");
        assert(document.documentElement.scrollWidth <= width, "Authentication overflow");
        assert(document.body.classList.contains("dark-mode") === (localStorage["vortex-theme"] === "dark"),
            "Authentication theme mismatch");
        for (const input of $(form).querySelectorAll("input")) {
            assert(input.labels.length && input.autocomplete && input.offsetHeight >= 48, "Field usability");
        }
    }
    async function check() {
        if (!sessionStorage.phase || sessionStorage.phase === "fragment") {
            await wait('[role="alert"] button');
            assert(!$(".app-view") && !calls.length, "Partial initialization");
            sessionStorage.phase = sessionStorage.phase ? "auth" : "fragment";
            click('[role="alert"] button');
            return;
        }
        if (location.pathname === "/reset-password/") {
            const phase = sessionStorage.phase;
            assert(!location.search && !location.hash && !localStorage.token, "Reset URL or login leaked");
            assert(innerWidth === width && document.documentElement.scrollWidth <= innerWidth, "Reset overflow");
            if (phase === "request-reset") {
                await wait("#request-reset:not([hidden])");
                checkAuth("#request-reset");
                fill("#reset-email", "hello@example.com");
                submit("#request-reset");
                submit("#request-reset");
                await contains("#reset-message", "check your inbox");
                assert($("#another-link").offsetWidth && !$("#request-reset").offsetWidth, "Recovery next step");
                assert(count("POST /forgot-password") === 1, "Duplicate reset request");
                sessionStorage.phase = "reset";
                location.assign("/__open-mail");
                return;
            }
            if (phase === "reset-invalid") {
                await contains("#reset-message", "invalid");
                assert($("#change-password").hidden && !calls.length, "Malformed link");
                sessionStorage.phase = "reset-login";
                click('a[href="/"]');
                return;
            }
            await wait("#change-password:not([hidden])");
            checkAuth("#change-password");
            assert(!document.body.innerText.includes("token="), "Reset token in page");
            assert(!JSON.stringify([localStorage, sessionStorage]).includes("eyJ"), "Stored reset token");
            fill("#new-password", "recovered-pass");
            fill("#confirm-password", "wrong");
            submit("#change-password");
            await contains("#reset-message", "do not match");
            assert(!calls.length, "Mismatch submitted");
            fill("#confirm-password", "recovered-pass");
            submit("#change-password");
            submit("#change-password");
            if (phase === "reset") {
                await contains("#reset-heading", "Password updated");
                assert(!$("#new-password").value && !localStorage.token, "Automatic login or retained password");
                sessionStorage.phase = "reset-replay";
                location.assign("/__open-mail");
            } else {
                await contains("#reset-message", "already used");
                assert(!$("#another-link").hidden && $("#change-password").hidden, "Unsafe reset replay");
                sessionStorage.phase = "reset-invalid";
                location.assign("/reset-password/#token=invalid");
            }
            assert(count("POST /reset-password") === 1, "Duplicate password update");
            return;
        }
        await wait(".app-view:not([hidden])");
        assert(innerWidth === width, "Wrong viewport " + innerWidth);
        assert([...document.styleSheets].length >= 11, "Missing CSS");
        const ids = [...document.querySelectorAll("[id]")].map(node => node.id);
        assert(new Set(ids).size === ids.length && document.querySelectorAll(".app-view").length === 8, "view IDs");
        if (sessionStorage.phase === "second-login") {
            assert(!localStorage.token && !calls.length, "First logout");
            sessionStorage.phase = "second-home";
            fill("#email", "hello22@example.com");
            fill("#password", "password123");
            submit("#login-form");
            return;
        }
        if (sessionStorage.phase === "second-home") {
            await contains(".feed-status", "More posts");
            assert(!count("GET /posts/recommended") && !$(".feed-follow"), "Owner-only full page");
            go("explore");
            await contains("#explore-results", "Offline archive");
            fill("#explore-search", "Text only");
            fill("#explore-sort", "oldest");
            submit("#explore-form");
            await contains("#explore-results", "No photos");
            assert(!window.injected, "Unsafe exploration results");
            sessionStorage.phase = "logout";
            click("#sidebar-logout-button");
            return;
        }
        if (sessionStorage.phase === "logout") {
            assert(!localStorage.token && !calls.length && !$("#auth-view").hidden, "Logout");
            localStorage["vortex-theme"] = "dark";
            sessionStorage.phase = "request-reset";
            click('a[href="/reset-password/"]');
            return;
        }
        if (sessionStorage.phase === "reset-login") {
            checkAuth("#login-form");
            fill("#email", "hello@example.com");
            fill("#password", "password123");
            submit("#login-form");
            await contains("#login-message", "Invalid Credentials");
            sessionStorage.phase = "reset-complete";
            fill("#password", "recovered-pass");
            submit("#login-form");
            return;
        }
        if (sessionStorage.phase === "reset-complete") {
            await wait("#home-view:not([hidden])");
            return finish("passed");
        }
        if (sessionStorage.phase === "auth") {
            assert(!calls.length, "Signed out API calls");
            checkAuth("#login-form");
            const forgot = $("#login-form .auth-link").getBoundingClientRect();
            const password = $("#password").getBoundingClientRect();
            assert(forgot.top >= password.bottom && Math.abs(forgot.right - password.right) < 1,
                "Forgot password placement");
            click("#show-register-button");
            checkAuth("#register-form");
            assert(document.activeElement === $("#register-email"), "Registration focus");
            fill("#register-email", "invalid");
            submit("#register-form");
            assert(!calls.length && $("#register-email").validity.typeMismatch, "Email validation");
            fill("#register-email", "local@example.com");
            fill("#register-username", "rejected");
            fill("#register-password", "password123");
            submit("#register-form");
            await contains("#register-message", unsafe);
            checkAuth("#register-form");
            assert(!$("#register-message img") && !window.injected, "Unsafe registration message");
            fill("#register-username", "local");
            submit("#register-form");
            assert($("#register-form button").disabled, "Registration pending state");
            await contains("#register-message", "Account created");
            click("#show-login-button");
            assert(document.activeElement === $("#email"), "Login focus");
            fill("#email", "local@example.com");
            fill("#password", "password123");
            submit("#login-form");
            assert($("#login-form button").disabled && $("#login-form button").textContent === "Signing in…",
                "Login pending state");
            await wait("#resend-verification-button:not([hidden])");
            click("#resend-verification-button");
            await contains("#login-message", "Verification email sent");
            assert(count("POST /resend-verification") === 1 && count("POST /users/") === 1, "Auth writes");
            sessionStorage.phase = "app";
            fill("#email", "hello@example.com");
            submit("#login-form");
            return;
        }
        if (sessionStorage.phase === "app") {
            await contains(".feed-status", unsafe);
            assert(!$("#feed img") && !count("GET /posts/recommended"), "Primary error handling");
            click(".feed-status button");
            await contains(".feed-status", "load recommendations");
            click(".feed-status button");
            await contains("#feed", "No posts");
            assert(count("GET /posts/feed") === 2 && !$("#feed h3"), "Independent retry and empty state");
            assert(document.querySelectorAll(".feed-status button").length === 2, "Empty actions");
            go("home");
            await contains(".feed-section > h3", "Recommended");
            await contains(".post-title", "Offline archive");
            assert(document.documentElement.scrollWidth <= innerWidth, "Recommendation overflow");
            click(".feed-status button");
            await wait('#feed [data-post-id="890"]');
            assert(document.querySelectorAll("#feed article").length === 11, "Recommendation dedupe");
            click(".like-button");
            await contains(".like-count", "1 likes");
            click(".bookmark-button");
            await contains(".bookmark-button", "▰");
            fill(".comment-input", unsafe);
            submit(".comment-form");
            await contains(".comment-text", unsafe);
            const beforeFollow = count("GET /posts/recommended");
            click(".feed-follow");
            document.querySelectorAll(".feed-follow")[1].click();
            await contains(".feed-section > h3", "Following");
            await contains(".feed-follow", "Unfollow");
            assert($(".like-button").getAttribute("aria-pressed") === "true" &&
                $(".bookmark-button").getAttribute("aria-pressed") === "true", "Viewer flags after follow");
            click(".feed-status button");
            await wait('#feed [data-post-id="890"]');
            assert(document.querySelectorAll("#feed article").length === 11 &&
                count("GET /posts/recommended") === beforeFollow, "Full primary should not request fallback");
            click(".bookmark-button");
            await contains(".bookmark-button", "▱");
            click(".feed-follow");
            await contains(".feed-section > h3", "Recommended");
            assert(count("POST /users/2/follow") === 1 && count("DELETE /users/2/follow") === 1, "Follow writes");
            click(".post-username");
            await contains("#traveler-profile-section", unsafe);
            assert(!count("GET /messages/conversations"), "Hidden inbox fetch");
            checkExploreIcon();
            click("#theme-toggle-button");
            assert(document.body.classList.contains("dark-mode"), "Dark mode");
            checkExploreIcon();
            go("create");
            assert(document.documentElement.scrollWidth <= innerWidth, "Composer overflow");
            assert(getComputedStyle($(".photo-upload-area")).backgroundColor !== "rgb(255, 255, 255)", "Dark uploader");
            fill("#post-title", unsafe);
            fill("#post-content", unsafe);
            fill("#post-tags", "hike, trail");
            fill("#post-trip-type", "Adventure");
            files("#post-image", 2);
            click(".create-preview-arrow-right");
            await contains(".create-preview-carousel-counter", "2 / 2");
            click("#remove-image-button");
            assert($("#post-image").files.length === 1 && $("#post-image").files[0].name === "0.png", "Remove selected preview");
            click("#clear-images-button");
            assert($("#image-preview-section").hidden, "Clear previews");
            files("#post-image", 2);
            submit("#create-post-form");
            submit("#create-post-form");
            await contains(".post-title", unsafe);
            assert(count("POST /posts/") === 1 && count("POST /posts/1/images") === 2 && count("POST /tags/attach") === 2, "Post writes");
            await loaded(".carousel-image");
            sessionStorage.phase = "photos";
            location.reload();
            return;
        }
        await loaded(".carousel-image");
        await contains("#feed", "Recommended");
        assert(document.querySelectorAll("#feed .feed-section").length === 2, "Sparse primary sections");
        await checkSwipe(".carousel-image");
        click(".carousel-right");
        await contains(".carousel-counter", "2 / 2");
        await loaded(".carousel-image", 33);
        click(".carousel-left");
        await loaded(".carousel-image");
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
        await loaded(".saved-post-image");
        await checkSwipe(".saved-post-image");
        assert($("#profile-post-modal").hidden, "Swipe opened saved post");
        $(".saved-post-card").focus();
        $(".saved-post-card").dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
        await contains("#profile-post-modal-title", unsafe);
        await loaded(".modal-photo");
        await checkSwipe(".modal-photo");
        click("#profile-post-modal-next");
        await loaded(".modal-photo", 33);
        click("#profile-post-modal-prev");
        await loaded(".modal-photo");
        assert(!$("#saved-view").textContent.includes("Hidden historic"), "Saved metadata");
        assert(!$("#profile-post-modal").textContent.includes("Hidden historic"), "Modal metadata");
        $("#close-profile-post-modal").dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
        assert($("#profile-post-modal").hidden && document.activeElement === $(".saved-post-card"), "Keyboard close");
        click(".saved-remove-button");
        await wait(".saved-empty-state");
        go("profile");
        await wait("#profile-trips-section:not([hidden]) .profile-trip-card");
        assert(!$(".profile-trip-card").textContent.includes("Hidden historic"), "Grid metadata");
        await loaded("#profile-trips-section:not([hidden]) .profile-trip-card img");
        await checkSwipe(".profile-trip-card img");
        swipe(".profile-trip-card img", -80);
        click(".profile-trip-card");
        await loaded(".modal-photo", 33);
        await contains("#profile-post-modal-counter", "2 / 2");
        click("#close-profile-post-modal");
        assert(!$("#my-profile-container").textContent.includes("hello@example.com") &&
            !$("#edit-email").getClientRects().length, "Profile exposed private email");
        click("#open-edit-profile-button");
        assert($("#edit-email").readOnly && $("#edit-email").value === "hello@example.com" &&
            $("#edit-email").offsetHeight && $("#edit-email").labels.length, "Owner email missing or editable");
        click("#cancel-edit-profile-button");
        assert(!$("#edit-email").getClientRects().length, "Email visible after cancelling");
        click("#open-edit-profile-button");
        fill("#edit-bio", unsafe);
        fill("#edit-home-country", "Norway");
        files("#edit-profile-picture", 1);
        submit("#edit-profile-form");
        await contains("#my-profile-container", unsafe);
        await contains("#my-profile-container", "Norway");
        await loaded("#my-profile-container img");
        go("explore");
        await contains("#explore-results", "Offline archive");
        const searches = count("GET /posts/");
        go("explore");
        assert(searches === count("GET /posts/"), "Redundant initial Explore load");
        fill("#explore-search", "no results");
        submit("#explore-form");
        await contains("#explore-results", "No posts found");
        fill("#explore-search", "#hike");
        submit("#explore-form");
        await contains("#explore-results", unsafe);
        assert(!$("#explore-results").textContent.includes("Hidden historic"), "Explore metadata");
        assert(document.documentElement.scrollWidth <= innerWidth, "Explore overflow");
        await loaded(".explore-photo");
        await checkSwipe(".explore-photo");
        assert(!$("#edit-email").value, "Profile email retained on navigation");
        fill("#explore-search", "Offline archive");
        submit("#explore-form");
        await wait("#explore-results .local-photo-missing input");
        const picker = $("#explore-results .local-photo-missing input");
        const invalid = new DataTransfer();
        invalid.items.add(new File(["<svg/>"], "fake.png", { type: "image/png" }));
        picker.files = invalid.files;
        picker.dispatchEvent(new Event("change"));
        await contains("#explore-results", "could not be decoded");
        files("#explore-results .local-photo-missing input", 1);
        await loaded("#explore-results .explore-photo");
        fill("#user-search-input", "error");
        submit("#user-search-form");
        await contains("#user-search-results", unsafe);
        assert(!$("#user-search-results img"), "Injected API error");
        fill("#user-search-input", "traveler");
        submit("#user-search-form");
        await contains(".user-search-result", unsafe);
        click(".user-search-result button");
        await contains(".profile-card", unsafe);
        await loaded("#profile-trips-section:not([hidden]) .profile-trip-card img");
        click(".profile-trip-card");
        await contains("#profile-post-modal-title", "Offline archive");
        await loaded(".modal-photo");
        click("#close-profile-post-modal");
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
        const prompts = [];
        window.prompt = (label, previous) => {
            prompts.push(label);
            return label.includes("title") ? "Updated" : previous;
        };
        click(".post-menu-button");
        click(".post-menu-edit");
        await contains(".post-title", "Updated");
        assert($(".carousel-counter") && document.querySelectorAll(".post-tag").length === 2, "Media and tags after edit");
        assert(prompts.length === 2 && !$("#feed").textContent.includes("Hidden historic"), "Legacy edit or display");
        assert(!$(".post-location, .saved-post-location, #profile-post-modal-location"), "Location placeholders");
        window.confirm = () => true;
        click(".post-menu-button");
        click(".post-menu-delete");
        await contains(".feed-section > h3", "Recommended");
        assert(count("PUT /posts/1") === 1 && count("DELETE /posts/1") === 1, "Owner writes");
        fill("#post-title", "No photos");
        fill("#post-content", "Text only");
        go("create");
        submit("#create-post-form");
        await contains(".post-title", "No photos");
        assert(!$('#feed [data-post-id="2"] .carousel-image') && !count("POST /posts/2/images"), "Text-only trip");
        go("profile");
        await wait("#profile-trips-section:not([hidden]) .profile-trip-card");
        click(".profile-trip-card");
        await contains("#profile-post-modal-title", "No photos");
        click("#close-profile-post-modal");
        click("#theme-toggle-button");
        sessionStorage.phase = "second-login";
        click("#sidebar-logout-button");
    }
    window.addEventListener("load", () => check().catch(error => finish(error.message)));
})();
