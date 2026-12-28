import { request, session } from "./api.js?v=08-profile";
import { byId, run, submit } from "./utils/dom.js?v=08-profile";

const send = (path, body) => request(path, { method: "POST", anonymous: true, body });

export function initAuth() {
    const message = byId("login-message");
    if (sessionStorage.getItem("session-expired")) {
        sessionStorage.removeItem("session-expired");
        message.textContent = "Your session expired. Please sign in again.";
    }
    const resend = byId("resend-verification-button");
    const email = byId("email");
    const registration = byId("register-form");
    const result = byId("register-message");

    const login = byId("login-form");
    const signIn = login.querySelector('[type="submit"]');
    submit(login, message, async () => {
        signIn.textContent = "Signing in…";
        resend.hidden = true;
        try {
            const data = await send("/login", new URLSearchParams({
                username: email.value, password: byId("password").value
            }));
            if (!data.access_token) throw new Error("Unable to log in. Please try again.");
            session.login(data.access_token);
        } catch (error) {
            if (error.status !== 403 || !error.message.includes("verify your email")) throw error;
            message.textContent = "Please verify your email before logging in. Check your inbox for the verification email.";
            resend.hidden = false;
        } finally {
            signIn.textContent = "Sign in";
        }
    });

    resend.onclick = () => run(resend, message, async () => {
        if (!email.value) throw new Error("Enter your email address first.");
        resend.textContent = "Sending...";
        try {
            const data = await send("/resend-verification", { email: email.value });
            message.textContent = data.message || "Verification email sent. Check your inbox.";
        } finally {
            resend.textContent = "Resend verification email";
        }
    });

    submit(registration, result, async () => {
        const control = registration.querySelector('[type="submit"]');
        control.textContent = "Creating account...";
        result.className = "auth-message-error";
        try {
            await send("/users/", {
                email: byId("register-email").value,
                username: byId("register-username").value,
                password: byId("register-password").value
            });
            result.className = "auth-message-success";
            result.textContent = "Account created! Check your email for a verification link. If it doesn't arrive, return to Sign in and use Resend verification email.";
            registration.reset();
        } catch (error) {
            if (error.status) throw error;
            result.textContent = "We couldn't confirm registration. Try logging in or resending verification before creating another account.";
        } finally {
            control.textContent = "Create account";
        }
    });

    function switchCard(register) {
        byId("login-card").classList.toggle("auth-card-hidden", register);
        byId("register-card").classList.toggle("auth-card-hidden", !register);
        byId(register ? "register-email" : "email").focus();
    }
    byId("show-register-button").onclick = () => switchCard(true);
    byId("show-login-button").onclick = () => switchCard(false);
    for (const id of ["logout-button", "sidebar-logout-button", "mobile-logout-button"]) {
        byId(id).onclick = session.logout;
    }
}
