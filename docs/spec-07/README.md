# Authentication review

Local Chrome captures at 1280 × 840 and 390 × 844. The photograph is the supplied PNG, displayed without overlays. Phone layouts reserve the screen for the form.

| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
| --- | --- | --- | --- | --- |
| Sign in | [View](desktop-login-light.png) | [View](desktop-login-dark.png) | [View](mobile-login-light.png) | [View](mobile-login-dark.png) |
| Create account | [View](desktop-registration-light.png) | [View](desktop-registration-dark.png) | [View](mobile-registration-light.png) | [View](mobile-registration-dark.png) |
| Request reset link | [View](desktop-recovery-light.png) | [View](desktop-recovery-dark.png) | [View](mobile-recovery-light.png) | [View](mobile-recovery-dark.png) |
| Choose new password | [View](desktop-reset-light.png) | [View](desktop-reset-dark.png) | [View](mobile-reset-light.png) | [View](mobile-reset-dark.png) |

## Manual review

1. From the project root, run `venv/bin/python -m http.server 5500 --directory travelsocial --bind 127.0.0.1` if that server is not already running. Open [the local site](http://127.0.0.1:5500/) in a fresh profile. Visual review needs only the static server.
2. Tab through Email, Password, Forgot password?, Sign in and Create account. Press Enter on Create account. Confirm focus moves to Email and an invalid email blocks submission. Return to Sign in and open Forgot password?.
3. Compare the desktop and phone widths in both themes. To preview dark mode in the fresh local profile, set the `vortex-theme` local storage key to `dark` in browser developer tools and reload. Set it to `light` to switch back.
4. Follow the [isolated test setup](../../README.md#testing) to exercise actual requests and captured email links. The browser suite opens the link, checks mismatched entries, changes the password, rejects reuse and verifies sign-in. Keep real credentials out of local tests.

The saved theme can also be changed from the signed-in app before logout. Mobile screenshots use Chrome emulation. A physical phone and native keyboard remain useful for final device review.
