// Invoked by live_messaging.py with ephemeral loopback workers and disposable profiles.
// Keep authentication frames and page data out of the test log.
const { spawn } = require("node:child_process");
const path = require("node:path");
const assert = require("node:assert/strict");
const { setTimeout: delay } = require("node:timers/promises");
const processes = [];
const chrome = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";

async function browser(name, port, width) {
    const proc = spawn(chrome, ["--headless", "--no-first-run", "--disable-background-networking",
        "--remote-debugging-pipe", "--user-data-dir=" + path.resolve("chrome-" + name),
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
        "--proxy-server=http://127.0.0.1:1", "--proxy-bypass-list=127.0.0.1", "about:blank"
    ], { stdio: ["ignore", "ignore", "ignore", "pipe", "pipe"] });
    processes.push(proc);
    let id = 0, buffer = "", sessionId, exceptions = 0;
    const pending = new Map();
    proc.stdio[4].setEncoding("utf8");
    proc.stdio[4].on("data", chunk => {
        buffer += chunk;
        let end;
        while ((end = buffer.indexOf("\0")) >= 0) {
            const packet = JSON.parse(buffer.slice(0, end));
            buffer = buffer.slice(end + 1);
            if (packet.method === "Runtime.exceptionThrown") exceptions++;
            if (packet.id) {
                pending.get(packet.id)?.(packet.result);
                pending.delete(packet.id);
            }
        }
    });
    function call(method, params = {}) {
        return new Promise(resolve => {
            pending.set(++id, resolve);
            proc.stdio[3].write(JSON.stringify({ id, method, params, sessionId }) + "\0");
        });
    }
    const { targetId } = await call("Target.createTarget", { url: "about:blank" });
    sessionId = (await call("Target.attachToTarget", { targetId, flatten: true })).sessionId;
    await call("Runtime.enable");
    await call("Page.enable");
    await call("Emulation.setDeviceMetricsOverride", { width, height: 820, deviceScaleFactor: 1, mobile: false });
    await call("Page.addScriptToEvaluateOnNewDocument", { source: `
        window.q = selector => document.querySelector(selector);
        window.click = selector => q(selector).click();
        window.selectPeer = id => click('.conversation[data-user-id="' + id + '"]');
        window.login = name => {
            q('#email').value = name + '@example.com';
            q('#password').value = 'synthetic-pass';
            q('#login-form').requestSubmit();
        };
        window.originalSocket = WebSocket;
        window.opens = 0;
        window.eventsSeen = 0;
        window.WebSocket = class extends originalSocket {
            constructor(url) {
                super(url);
                window.stream = this;
                this.addEventListener('message', e => {
                    const event = JSON.parse(e.data);
                    if (event.type === 'ready') window.opens++;
                    if (event.type === 'message.created') {
                        window.lastEvent = e.data;
                        window.eventsSeen++;
                    }
                });
            }
        };
        window.realFetch = fetch;
        window.writes = 0;
        window.fetch = async (url, options) => {
            const send = url.endsWith('/messages/') && options?.method === 'POST';
            if (send) writes++;
            const result = await realFetch(url, options);
            if (window.pauseHistory && url.includes('/messages/1?')) {
                window.paused = true;
                await new Promise(resolve => window.release = resolve);
            }
            if (send && window.loseConfirmation) {
                window.loseConfirmation = false;
                throw new Error('response interrupted');
            }
            return result;
        };
    ` });
    const run = async expression => {
        const reply = await call("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
        if (reply?.exceptionDetails || exceptions) throw Error(name + " browser exception during " + expression.slice(0, 46));
        return reply?.result?.value;
    };
    async function wait(expression) {
        for (let i = 0; i < 450; i++) {
            if (await run(expression)) return;
            await delay(35);
        }
        throw Error(name + " timeout waiting for " + expression);
    }
    await call("Page.navigate", { url: "http://127.0.0.1:" + port + "/index.html" });
    await wait("!!document.querySelector('#auth-view:not([hidden])')");
    await run("login('" + name + "')");
    await wait("window.opens === 1 && !!q('#home-view:not([hidden])')");
    await run('click(\'.sidebar [data-view="messages"]\')');
    return { run, wait, async hide() {
        const background = await call("Target.createTarget", {url: "about:blank"});
        await wait("document.hidden");
        return async () => {
            await call("Target.closeTarget", {targetId: background.targetId});
            await wait("!document.hidden");
        };
    }, async send(text) {
        await wait("!q('#message-form button').disabled");
        await run("q('#message-input').value=" + JSON.stringify(text) +
            ";q('#message-form').requestSubmit();q('#message-form').requestSubmit()");
    } };
}

async function check() {
    const [left, right] = process.argv.slice(2);
    assert([left, right].every(p => /^\d+$/.test(p)));
    const [a, b, c] = await Promise.all([browser("a", left, 1280), browser("b", right, 390), browser("c", left, 920)]);
    for (const page of [a, b]) {
        await page.wait("!!q('.conversation')");
        await page.run("click('.conversation')");
        await page.wait("q('#messages-container').textContent.includes('recovered')");
    }
    await b.wait("!!q('.new-messages-divider')");
    await c.wait("q('#conversations-container').textContent.includes('No conversations')");
    await a.run("click('#theme-toggle-button')");
    const text = '<img src=x onerror="window.injected=1"> 🌍\n"two lines"';
    for (const [from, to, content] of [[a, b, text], [b, a, "return trip"]]) {
        const start = Date.now();
        await from.send(content);
        await to.wait("[...document.querySelectorAll('.received .message-text')].some(n=>n.textContent===" +
            JSON.stringify(content) + ")");
        console.log("Submit to visible recipient bubble (ms)", Date.now() - start);
        await from.wait("q('#message-input').value === ''");
        assert.equal(await from.run("writes"), 1);
    }
    await b.wait("q('#sidebar-notification-count').textContent === '5'");
    await b.run("window.beforeReplay=document.querySelectorAll('.message-row').length");
    await b.run("stream.dispatchEvent(new MessageEvent('message',{data:lastEvent}))");
    await delay(250);
    assert(await b.run("document.querySelectorAll('.message-row').length===beforeReplay && !window.injected && !q('.message-text img')"));
    assert(await c.run("eventsSeen===0 && !q('.conversation')"));
    const show = await b.hide();
    await a.send("background unread");
    await a.wait("q('#message-input').value === ''");
    await delay(250);
    const unread = "import('/js/api.js?v=05-recovery').then(api=>api.request('/messages/2?mark_read=false')).then(data=>data.messages.at(-1).is_read)";
    assert.equal(await a.run(unread), false, "Hidden tab must preserve unread");
    await show();
    await b.wait("q('#messages-container').textContent.includes('background unread')");
    await a.wait(unread);
    await b.run("click('#mobile-messages-back-button')");
    await a.send("while on inbox");
    await b.wait("q('.conversation-unread')?.textContent==='1'");
    await b.wait("q('.conversation-preview').textContent==='while on inbox'");
    await b.run("selectPeer(1)");
    await b.wait("q('#messages-container').textContent.includes('while on inbox')");
    await b.wait("!q('.conversation-unread')");
    // A different peer must update the inbox without changing the open chat.
    await c.run(`import('/js/api.js?v=05-recovery').then(api=>api.post('/messages/',{receiver_id:2,content:'other chat'})).then(()=>true)`);
    await b.wait("!!q('.conversation[data-user-id=\"3\"] .conversation-unread')");
    assert(await b.run("!q('#messages-container').textContent.includes('other chat')"));
    await b.run("click('#mobile-messages-back-button');window.pauseHistory=true;selectPeer(1)");
    await b.wait("window.paused");
    await b.run("click('#mobile-messages-back-button');selectPeer(3);window.pauseHistory=false;release()");
    await b.wait("q('.received .message-text')?.textContent==='other chat'");
    await b.run("click('#mobile-messages-back-button');selectPeer(1)");
    await b.wait("q('#messages-container').textContent.includes('while on inbox')");
    // Disconnect only B's live stream, preserving HTTP access.
    await b.run("window.liveClass=WebSocket;window.WebSocket=undefined;stream.close()");
    await b.wait("q('#live-status').textContent.includes('disconnected')");
    await a.send("disconnected fallback");
    await b.wait("q('#messages-container').textContent.includes('disconnected fallback')");
    assert(await b.run("opens===1"));
    await a.send("missed during disconnect");
    await a.wait("q('#message-input').value === ''");
    await b.run("window.WebSocket=liveClass;window.dispatchEvent(new Event('online'))");
    await b.wait("opens===2 && q('#messages-container').textContent.includes('missed during disconnect')");
    // Simulate losing the HTTP confirmation after commit. Never retry a write.
    await a.run("window.loseConfirmation=true");
    await a.send("uncertain delivery");
    await a.wait("q('#messages-container').textContent.includes('uncertain delivery') && !q('#message-form button').disabled");
    assert(await a.run("writes===6 && q('#message-input').value==='uncertain delivery'"));
    for (let i = 0; i < 12; i++) {
        await a.send("history " + i + " ".repeat(2) + "long line ".repeat(14));
        await a.wait("q('#message-input').value===''");
    }
    await b.wait("q('#messages-container').textContent.includes('history 11')");
    assert(await b.run("q('#messages-container').scrollHeight > q('#messages-container').clientHeight + 100"));
    await b.run("q('#messages-container').scrollTop=0");
    await a.send("keep my place");
    await b.wait("q('#messages-container').textContent.includes('keep my place')");
    assert(await b.run("q('#messages-container').scrollTop < 10 && !window.injected"));
    await a.wait("q('#message-input').value===''");
    assert.equal(await a.run(unread), false, "Scrolled up must preserve unread");
    await b.run("q('#messages-container').scrollTop=q('#messages-container').scrollHeight");
    await a.wait(unread);
    await b.run("click('#sidebar-logout-button')");
    await b.wait("!!document.querySelector('#auth-view:not([hidden])')");
    assert(await b.run("!localStorage.token && !window.stream"));
    await b.run("login('b')");
    await b.wait("window.opens===1 && !!q('#home-view:not([hidden])')");
    await c.run("stream.dispatchEvent(new CloseEvent('close', {code:4401}))");
    await c.wait("!!document.querySelector('#auth-view:not([hidden])')");
    assert(await c.run("!localStorage.token && !window.stream && q('#login-message').textContent.includes('expired')"));
    console.log("Three Chrome sessions, mobile, themes, isolation, read state, peer switch, replay, reconnect, uncertain send, scroll, logout and relogin passed");
}
const timeout = setTimeout(() => { for (const p of processes) p.kill(); process.exit(1); }, 105000);
check().catch(error => { console.error(error.message); process.exitCode = 1; }).finally(() => {
    clearTimeout(timeout);
    for (const p of processes) p.kill();
});
