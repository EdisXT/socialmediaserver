const assert = require("node:assert/strict");
const { readFileSync, readdirSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { apiOrigin } = require("../travelsocial/js/config.js");
const { request, session, uploadMedia } = require("../travelsocial/js/api.js");
const { imageUrl } = require("../travelsocial/js/utils/dom.js");
const { photos } = require("../travelsocial/js/components/post-card.js");

const root = join(__dirname, "../travelsocial");
const read = path => readFileSync(join(root, path), "utf8");
global.location = new URL("http://127.0.0.1:5500/");
Object.defineProperty(global, "localStorage", {
    value: { getItem: key => key === "token" ? "synthetic" : null }
});

for (const host of ["localhost", "127.0.0.1"]) {
    test(host + " stays local", async t => {
        t.mock.method(global, "fetch", () => assert.fail("Unexpected network request"));
        global.location = new URL("http://" + host + ":5500");
        assert.equal(apiOrigin(location.origin), "http://127.0.0.1:8000");
        assert.equal(session.token, "synthetic");
        await assert.rejects(uploadMedia({}), /Choose a JPEG/);
    });
}

test("only exact live sites select the live API", () => {
    for (const origin of ["https://emberlylife.net", "https://www.emberlylife.net"]) {
        assert.equal(apiOrigin(origin), "https://api.emberlylife.net");
    }
});

test("unsupported origins fail closed", () => {
    for (const origin of ["null", "http://localhost:5501", "http://emberlylife.net",
        "https://emberlylife.net.invalid", "https://emberlylife.net:8443"]) {
        assert.throws(() => apiOrigin(origin), /Configuration error.*127\.0\.0\.1:5500/);
    }
});

test("one module entry and complete, script-free views with unique IDs", () => {
    const shell = read("index.html");
    assert.equal(shell.match(/<script/g).length, 1);
    const entry = shell.match(/<script type="module" src="js\/bootstrap\.js(\?v=[\w-]+)">/);
    assert.ok(entry, "Versioned module entry required");
    const views = readdirSync(join(root, "views")).filter(name => name.endsWith(".html"));
    assert.equal(views.length, 9);
    const markup = views.map(name => read("views/" + name)).join("\n");
    assert.doesNotMatch(markup, /<script|\son\w+=/i);
    const ids = [...(shell + markup).matchAll(/\sid="([^"]+)"/g)].map(match => match[1]);
    assert.equal(new Set(ids).size, ids.length);
    const modules = readdirSync(join(root, "js"), { recursive: true }).filter(name => name.endsWith(".js"));
    for (const name of modules) {
        const source = read("js/" + name);
        for (const [, specifier] of source.matchAll(/(?:from |import\()["'](\.[^"']+)["']/g)) {
            assert.ok(specifier.endsWith(entry[1]), name + " has stale dependency " + specifier);
        }
        assert.doesNotMatch(source, /innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
        if (name !== "config.js") assert.doesNotMatch(source, /api\.emberlylife\.net/);
        for (const [, id] of source.matchAll(/byId\("([^"]+)"\)/g)) assert.ok(ids.includes(id), id);
    }
});

test("API handles JSON, bearer, public form login, 204 and errors", async t => {
    const fetch = t.mock.method(global, "fetch", async () => new Response(null, { status: 204 }));
    assert.equal(await request("/bookmarks/1", { method: "DELETE" }), null);
    assert.equal(fetch.mock.calls[0].arguments[1].headers.Authorization, "Bearer synthetic");
    const form = new URLSearchParams({ username: "test" });
    await request("/login", { method: "POST", body: form, anonymous: true });
    assert.deepEqual(fetch.mock.calls[1].arguments[1].headers, {});
    fetch.mock.mockImplementation(async () => Response.json({ detail: [{ msg: "<invalid>" }] }, { status: 422 }));
    await assert.rejects(request("/posts/", { method: "POST", body: { title: "A" } }),
        { status: 422, message: "<invalid>" });
    assert.equal(fetch.mock.calls[2].arguments[1].body, '{"title":"A"}');
    fetch.mock.mockImplementation(async () => new Response("<html>", { status: 502 }));
    await assert.rejects(request("/posts/"), { status: 502 });
});

test("media ignores unsafe, remote local-test and duplicate URLs", () => {
    for (const url of ["javascript:alert(1)", "data:text/html,x", "blob:" + location.origin + "/abc", "//remote.invalid/a", "https://example.org/a"]) {
        assert.equal(imageUrl(url), null);
    }
    const url = "/images/auth-background.jpg";
    assert.deepEqual(photos({ images: [{ image_url: url }], image_url: url }), [location.origin + url]);
    assert.deepEqual(photos({ image_url: url }), [location.origin + url]);
});

test("post views and scripts have no retired metadata controls or bindings", () => {
    for (const folder of ["js", "views", "css"]) {
        for (const file of readdirSync(join(root, folder), { recursive: true })) {
            if (!/\.(js|html|css)$/.test(file)) continue;
            const source = read(folder + "/" + file);
            assert.doesNotMatch(source,
                /(?:post|explore)-(?:country|city|start-date|end-date)|post-(?:modal-)?location|\b(?:start_date|end_date)\b/, file);
        }
    }
    assert.match(read("views/profile.html"), /id="edit-home-country"/);
});

test("legacy Cloudinary photos resolve only to offline copies locally", () => {
    const path = "/x1x2g1sa/image/upload/v123/archive.jpg";
    const url = "https://res.cloudinary.com" + path;
    const key = "/__vortex_photos__/mirror" + path;
    assert.deepEqual(photos({ image_url: url, images: [{ image_url: url }] }), [key]);
    assert.equal(imageUrl(key), key);
    assert.equal(imageUrl("https://example.com/seed.jpg"), "/__vortex_photos__/example/seed.jpg");
    for (const invalid of ["http://res.cloudinary.com" + path, "https://res.cloudinary.com.invalid" + path,
        "https://user@res.cloudinary.com" + path, url + ".svg", url.replace("x1x2g1sa", "other")]) {
        assert.equal(imageUrl(invalid), null);
    }
});

test("live HTTPS sites keep HTTPS images and multipart uploads with mocked transport", async t => {
    const previous = location;
    t.after(() => { global.location = previous; });
    global.location = new URL("https://emberlylife.net");
    const photo = "https://res.cloudinary.com/x1x2g1sa/image/upload/v123/archive.jpg";
    t.mock.method(global, "fetch", async (url, options) => {
        assert.equal(url, "https://api.cloudinary.com/v1_1/x1x2g1sa/image/upload");
        assert.equal(options.method, "POST");
        assert.ok(options.body.get("file") instanceof Blob);
        assert.ok(options.body.has("upload_preset"));
        return Response.json({ secure_url: photo });
    });
    assert.equal(await uploadMedia(new Blob(["image"])), photo);
    assert.equal(imageUrl(photo), photo);
    assert.equal(imageUrl("/__vortex_photos__/test"), null);
    assert.equal(imageUrl("http://example.invalid/photo.jpg"), null);
});

test("production renders Cloudinary directly and never opens Cache Storage or the local picker", async t => {
    const { postPhoto } = require("../travelsocial/js/components/post-card.js");
    const { readLocal, storeLocal } = require("../travelsocial/js/local-media.js");
    const previous = location;
    t.after(() => {
        global.location = previous;
        delete global.document;
        delete global.caches;
    });
    const key = "/__vortex_photos__/12345678-1234-4123-8123-123456789abc";
    const photo = "https://res.cloudinary.com/x1x2g1sa/image/upload/v123/archive.jpg";
    global.caches = { open: t.mock.fn(() => assert.fail("Cache Storage must stay unused")) };
    global.document = { createElement(tag) {
        assert.equal(tag, "img");
        return { append() {}, removeAttribute() {}, replaceWith(value) { assert.equal(value, "No photo"); } };
    } };
    t.mock.method(global, "fetch", async () => Response.json({ secure_url: "https://example.invalid" + key }));
    for (const origin of ["https://emberlylife.net", "https://www.emberlylife.net"]) {
        global.location = new URL(origin);
        const img = postPhoto(photo, "Archive");
        assert.equal(img.src, photo);
        img.onerror();
        assert.equal(postPhoto(key, "Offline"), "No photo");
        assert.deepEqual(photos({ image_url: key, images: [{ image_url: photo }] }), [photo]);
        assert.equal(await readLocal(key), null);
        await assert.rejects(storeLocal({}, key), /Local photos unavailable/);
        await assert.rejects(uploadMedia(new Blob(["test"])), /Invalid upload/);
    }
    assert.equal(caches.open.mock.callCount(), 0);
});

test("message sockets use the exact API host with no query or credentials", () => {
    const { streamUrl } = require("../travelsocial/js/realtime.js");
    assert.equal(streamUrl("http://localhost:5500"), "ws://127.0.0.1:8000/ws/messages");
    for (const origin of ["https://emberlylife.net", "https://www.emberlylife.net"]) {
        assert.equal(streamUrl(origin), "wss://api.emberlylife.net/ws/messages");
    }
    assert.throws(() => streamUrl("https://example.invalid"), /Configuration error/);
});

test("static references resolve locally with one release version", () => {
    const version = read("index.html").match(/bootstrap\.js(\?v=[\w-]+)/)[1];
    const origin = "http://127.0.0.1:5500";
    function check(resource, url) {
        if (resource.startsWith("data:") || resource.startsWith("#")) return;
        const target = new URL(resource, url);
        assert.equal(target.origin, origin);
        const path = target.pathname.endsWith("/") ? target.pathname + "index.html" : target.pathname;
        assert.ok(read(path.slice(1)).length, resource);
        if (/\.(js|css|html)$/.test(target.pathname)) assert.equal(target.search, version);
    }
    for (const name of readdirSync(root, { recursive: true })) {
        if (!/\.(html|js|css)$/.test(name)) continue;
        const source = read(name);
        const url = new URL(name.startsWith("views/") ? "/" : name, origin);
        if (name.endsWith(".js")) {
            for (const [, path] of source.matchAll(/(?:from |import\()["'](\.[^"']+)["']/g)) check(path, url);
        } else {
            for (const [, path] of source.matchAll(/(?:src=|href=|url\()["']?([^"')\s>]+)/g)) check(path, url);
        }
    }
    assert.ok(read("js/app.js").includes('".html' + version + '"'));
    assert.match(read("js/app.js"), /mode: "same-origin", redirect: "error"/);
});

test("an account switch blocks stale responses and writes from the previous document", async t => {
    const storage = t.mock.method(localStorage, "getItem", () => "synthetic");
    const fetch = t.mock.method(global, "fetch", async () => {
        storage.mock.mockImplementation(() => "another-session");
        return Response.json({ private: true });
    });
    await assert.rejects(request("/users/me"), /Session changed/);
    await assert.rejects(request("/messages/", { method: "POST", body: {} }), /Session changed/);
    assert.equal(fetch.mock.callCount(), 1);
});
