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
        await assert.rejects(uploadMedia({}), /disabled locally/);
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
    assert.match(shell, /<script type="module" src="js\/app.js">/);
    const views = readdirSync(join(root, "views")).filter(name => name.endsWith(".html"));
    assert.equal(views.length, 9);
    const markup = views.map(name => read("views/" + name)).join("\n");
    assert.doesNotMatch(markup, /<script|\son\w+=/i);
    const ids = [...(shell + markup).matchAll(/\sid="([^"]+)"/g)].map(match => match[1]);
    assert.equal(new Set(ids).size, ids.length);
    const modules = readdirSync(join(root, "js"), { recursive: true }).filter(name => name.endsWith(".js"));
    for (const name of modules) {
        const source = read("js/" + name);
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
