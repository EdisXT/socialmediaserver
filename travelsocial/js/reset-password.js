// Read a fragment from a new email or a query from a legacy link. Never put
// either in storage or carry it to the login page, even on a loading error.
async function startRecovery() {
    const tokens = [
        ...new URLSearchParams(location.hash.slice(1)).getAll("token"),
        ...new URLSearchParams(location.search).getAll("token")
    ];
    const openedLink = Boolean(location.search || location.hash);
    history.replaceState(null, "", location.pathname);
    // Opening another link in this same tab can be a fragment-only navigation.
    window.addEventListener("hashchange", () => location.reload(), { once: true });
    let token = tokens.length === 1 ? tokens[0] : "";
    tokens.length = 0;

    // A blocked preference store must not prevent an anonymous password reset.
    try {
        document.body.classList.toggle("dark-mode", localStorage.getItem("vortex-theme") === "dark");
    } catch {
        // Keep the default light theme.
    }
    const [{ request }, { submit }] = await Promise.all([
        import("./api.js?v=08-profile"), import("./utils/dom.js?v=08-profile")
    ]);
    const requestForm = document.querySelector("#request-reset");
    const changeForm = document.querySelector("#change-password");
    const message = document.querySelector("#reset-message");
    const hint = document.querySelector("#reset-hint");
    const another = document.querySelector("#another-link");
    const send = (path, body) => request(path, { anonymous: true, method: "POST", body });
    message.textContent = "";

    function invalidLink() {
        token = "";
        changeForm.reset();
        changeForm.hidden = true;
        hint.hidden = true;
        another.hidden = false;
        message.textContent = "This link is invalid, expired or already used. Request a new one.";
    }

    if (!openedLink) {
        requestForm.hidden = false;
        submit(requestForm, message, async () => {
            message.textContent = "Requesting a link…";
            try {
                await send("/forgot-password", { email: document.querySelector("#reset-email").value.trim() });
                requestForm.reset();
                requestForm.hidden = true;
                hint.hidden = true;
                another.hidden = false;
                message.textContent = "If an account matches that address, check your inbox for a reset link. It expires in 15 minutes.";
            } catch (error) {
                message.textContent = error.status === 422 ? "Enter a valid email address." :
                    "We couldn't request a link. Please try again later.";
            }
        });
        return;
    }
    if (!token || token.length > 4096 || !/^[\w-]+\.[\w-]+\.[\w-]+$/.test(token)) return invalidLink();

    document.querySelector("#reset-heading").textContent = "Choose a new password";
    hint.textContent = "Use a unique password. Both entries must match.";
    changeForm.hidden = false;
    submit(changeForm, message, async () => {
        if (!token) return;
        const password = document.querySelector("#new-password").value;
        if (!password.trim() || new TextEncoder().encode(password).length > 72) {
            message.textContent = "Enter a nonblank password of at most 72 UTF-8 bytes.";
            return;
        }
        if (password !== document.querySelector("#confirm-password").value) {
            message.textContent = "Passwords do not match.";
            return;
        }
        message.textContent = "Saving your new password…";
        try {
            await send("/reset-password", { token, new_password: password });
            token = "";
            changeForm.reset();
            changeForm.hidden = true;
            hint.hidden = true;
            document.querySelector("#reset-heading").textContent = "Password updated";
            message.textContent = "You can now sign in with your new password.";
        } catch (error) {
            if ([400, 401, 404].includes(error.status)) return invalidLink();
            message.textContent = error.status === 422 ? "Check your new password and try again." :
                "We couldn't confirm the change. Try signing in or request a new link.";
            another.hidden = false;
        }
    });
    window.addEventListener("pagehide", invalidLink, { once: true });
}

startRecovery().catch(() => {
    document.querySelector("#reset-message").textContent = "Password recovery couldn't load. Reopen the link and try again.";
});
