const loginForm = document.getElementById("loginForm");

const passwordInput = document.getElementById("password");

const togglePassword = document.getElementById(
    "togglePassword"
);

const logoutButton = document.getElementById(
    "logoutButton"
);


if (togglePassword && passwordInput) {

    togglePassword.addEventListener("click", () => {

        const hidden = passwordInput.type === "password";

        passwordInput.type = hidden
            ? "text"
            : "password";

        togglePassword.textContent = hidden
            ? "Hide"
            : "Show";

        togglePassword.setAttribute(
            "aria-pressed",
            String(hidden)
        );

        togglePassword.setAttribute(
            "aria-label",
            hidden
                ? "Hide password"
                : "Show password"
        );

    });

}


if (loginForm) {

    loginForm.addEventListener("submit", async (event) => {

        event.preventDefault();

        const email = document.getElementById(
            "email"
        ).value.trim();

        const password = passwordInput.value;

        const loginButton = document.getElementById(
            "loginButton"
        );

        const buttonText = document.getElementById(
            "buttonText"
        );

        const spinner = document.getElementById(
            "buttonSpinner"
        );

        const errorBox = document.getElementById(
            "loginError"
        );

        errorBox.hidden = true;

        loginButton.disabled = true;

        buttonText.textContent = "Signing in...";

        spinner.hidden = false;

        try {

            const response = await fetch(
                "/api/v1/browser/login",
                {
                    method: "POST",

                    credentials: "same-origin",

                    headers: {
                        "Content-Type": "application/json"
                    },

                    body: JSON.stringify({
                        email,
                        password
                    })
                }
            );

            if (!response.ok) {

                if (response.status === 429) {

                    const retryAfter = Number(
                        response.headers.get("Retry-After")
                    );

                    const minutes = Math.max(
                        1,
                        Math.ceil(
                            (retryAfter || 900) / 60
                        )
                    );

                    throw new Error(
                        `Too many login attempts. ` +
                        `Please try again in approximately ` +
                        `${minutes} minute(s).`
                    );

                }

                if (response.status === 401) {

                    throw new Error(
                        "Incorrect email or password."
                    );

                }

                if (response.status === 403) {

                    throw new Error(
                        "Open the application using its configured address."
                    );

                }

                if (response.status === 422) {

                    throw new Error(
                        "Enter a valid email and password."
                    );

                }

                throw new Error(
                    "Unable to sign in. Please try again."
                );

            }

            passwordInput.value = "";

            window.location.replace("/dashboard");

        } catch (error) {

            errorBox.textContent =
                error instanceof TypeError
                    ? "Unable to connect to the server."
                    : error.message;

            errorBox.hidden = false;

            passwordInput.value = "";

            passwordInput.focus();

        } finally {

            loginButton.disabled = false;

            buttonText.textContent =
                "Sign in to workspace";

            spinner.hidden = true;

        }

    });

}


if (logoutButton) {

    logoutButton.addEventListener("click", async () => {

        const errorBox = document.getElementById(
            "logoutError"
        );

        logoutButton.disabled = true;

        logoutButton.textContent = "Signing out...";

        errorBox.hidden = true;

        try {

            const response = await fetch(
                "/api/v1/browser/logout",
                {
                    method: "POST",

                    credentials: "same-origin"
                }
            );

            if (!response.ok) {

                throw new Error(
                    "Unable to sign out. Please try again."
                );

            }

            window.location.replace("/login");

        } catch (error) {

            errorBox.textContent = error.message;

            errorBox.hidden = false;

            logoutButton.disabled = false;

            logoutButton.textContent = "Sign out";

        }

    });

}


window.addEventListener("pageshow", (event) => {

    if (event.persisted) {

        window.location.reload();

    }

});