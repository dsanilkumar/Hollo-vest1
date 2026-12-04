(() => {

    "use strict";

    const $ = id => document.getElementById(id);

    const mode = document.body.dataset.securityMode;

    const ACCOUNT_API = "/api/v1/browser/account";

    const SECURITY_API = "/api/v1/browser/security";

    let notificationTimer = null;

    let busy = false;

    let eventOffset = 0;

    let eventVersion = 0;

    const eventLimit = 25;


    function element(
        tag,
        className = "",
        text = ""
    ) {

        const item = document.createElement(tag);

        if (className) {

            item.className = className;

        }

        item.textContent = String(text ?? "");

        return item;

    }


    function showError(id, message) {

        const box = $(id);

        if (!box) {

            return;

        }

        box.textContent = message;

        box.hidden = false;

    }


    function clearError(id) {

        const box = $(id);

        if (!box) {

            return;

        }

        box.textContent = "";

        box.hidden = true;

    }


    function notify(message) {

        const box = $("securityMessage");

        clearTimeout(notificationTimer);

        box.textContent = message;

        box.hidden = false;

        notificationTimer = setTimeout(() => {

            box.hidden = true;

        }, 4000);

    }


    function titleLabel(value) {

        return String(value ?? "")
            .replaceAll("_", " ")
            .replace(/\b\w/g, letter =>
                letter.toUpperCase()
            );

    }


    function formatDate(value) {

        if (!value) {

            return "Not available";

        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {

            return "Not available";

        }

        return new Intl.DateTimeFormat(
            "en-IN",
            {
                dateStyle: "medium",
                timeStyle: "short",
                timeZone: "Asia/Kolkata"
            }
        ).format(date);

    }


    async function request(
        url,
        method = "GET",
        payload = undefined,
        redirectOnUnauthorized = true
    ) {

        const options = {
            method,
            credentials: "same-origin",
            cache: "no-store"
        };

        if (payload !== undefined) {

            options.headers = {
                "Content-Type": "application/json"
            };

            options.body = JSON.stringify(payload);

        }

        const response = await fetch(
            url,
            options
        );

        let data = {};

        try {

            data = await response.json();

        } catch {

            data = {};

        }

        if (
            response.status === 401
            && redirectOnUnauthorized
        ) {

            window.location.replace("/login");

            throw new Error(
                "Your session has expired."
            );

        }

        if (!response.ok) {

            if (response.status === 422) {

                throw new Error(
                    "Please check all required fields."
                );

            }

            if (typeof data.detail === "string") {

                throw new Error(data.detail);

            }

            if (data.detail?.message) {

                throw new Error(
                    data.detail.message
                );

            }

            throw new Error(
                "Unable to complete the request."
            );

        }

        return data;

    }


    async function loadStatistics() {

        const data = await request(
            `${SECURITY_API}/statistics`
        );

        document.querySelectorAll(
            "[data-security-stat]"
        ).forEach(item => {

            item.textContent =
                data[item.dataset.securityStat] ?? 0;

        });

    }


    function renderEvents(data) {

        const container = $("securityRows");

        container.replaceChildren();

        if (!data.events.length) {

            const row = element("tr");

            const cell = element(
                "td",
                "empty-table",
                "No matching security events found."
            );

            cell.colSpan = 6;

            row.appendChild(cell);

            container.appendChild(row);

        }

        data.events.forEach(event => {

            const row = element("tr");

            const eventCell = element("td");

            eventCell.appendChild(
                element(
                    "strong",
                    "security-event-name",
                    titleLabel(event.action)
                )
            );

            row.appendChild(eventCell);

            row.appendChild(
                element(
                    "td",
                    "",
                    event.actor_name
                )
            );

            row.appendChild(
                element(
                    "td",
                    "",
                    event.target_name
                )
            );

            row.appendChild(
                element(
                    "td",
                    "",
                    event.organization_name
                )
            );

            const outcomeCell = element("td");

            const outcomeClass =
                event.outcome === "success"
                    ? "success"
                    : event.outcome === "failed"
                        ? "failed"
                        : "neutral";

            outcomeCell.appendChild(
                element(
                    "span",
                    `security-outcome ${outcomeClass}`,
                    titleLabel(event.outcome)
                )
            );

            row.appendChild(outcomeCell);

            row.appendChild(
                element(
                    "td",
                    "",
                    formatDate(event.created_at)
                )
            );

            container.appendChild(row);

        });

        const start = data.total
            ? data.offset + 1
            : 0;

        const end = Math.min(
            data.offset + data.events.length,
            data.total
        );

        $("eventPageInfo").textContent =
            `${start}–${end} of ${data.total} events`;

        $("previousEvents").disabled =
            data.offset === 0;

        $("nextEvents").disabled =
            end >= data.total;

    }


    async function loadEvents() {

        const version = ++eventVersion;

        clearError("securityPageError");

        $("previousEvents").disabled = true;

        $("nextEvents").disabled = true;

        const params = new URLSearchParams({
            days: $("eventDays").value,
            limit: String(eventLimit),
            offset: String(eventOffset)
        });

        if ($("eventAction").value) {

            params.set(
                "action",
                $("eventAction").value
            );

        }

        if ($("eventOutcome").value) {

            params.set(
                "outcome",
                $("eventOutcome").value
            );

        }

        try {

            const data = await request(
                `${SECURITY_API}/events?${params}`
            );

            if (version !== eventVersion) {

                return false;

            }

            if (
                data.events.length === 0
                && eventOffset > 0
            ) {

                eventOffset = Math.max(
                    0,
                    Math.floor(
                        Math.max(0, data.total - 1)
                        / eventLimit
                    ) * eventLimit
                );

                return loadEvents();

            }

            renderEvents(data);

            return true;

        } catch (error) {

            if (version === eventVersion) {

                showError(
                    "securityPageError",
                    error.message
                );

                $("eventPageInfo").textContent =
                    "Unable to load records";

                $("previousEvents").disabled =
                    eventOffset === 0;

            }

            return false;

        }

    }


    async function refreshSecurity() {

        const button = $("refreshSecurity");

        button.disabled = true;

        button.textContent = "Refreshing...";

        clearError("securityPageError");

        try {

            await loadStatistics();

            const loaded = await loadEvents();

            if (loaded) {

                notify("Security data refreshed.");

            }

        } catch (error) {

            showError(
                "securityPageError",
                error.message
            );

        } finally {

            button.disabled = false;

            button.textContent = "Refresh data";

        }

    }


    function initializeSecurity() {

        [
            "eventAction",
            "eventOutcome",
            "eventDays"
        ].forEach(id => {

            $(id).addEventListener(
                "change",
                () => {

                    eventOffset = 0;

                    loadEvents();

                }
            );

        });

        $("previousEvents").addEventListener(
            "click",
            () => {

                eventOffset = Math.max(
                    0,
                    eventOffset - eventLimit
                );

                loadEvents();

            }
        );

        $("nextEvents").addEventListener(
            "click",
            () => {

                eventOffset += eventLimit;

                loadEvents();

            }
        );

        $("refreshSecurity").addEventListener(
            "click",
            refreshSecurity
        );

        refreshSecurity();

    }


    function renderProfile(profile) {

        const container = $("accountProfile");

        container.replaceChildren();

        const fields = [
            ["Full name", profile.full_name],
            ["Email address", profile.email],
            ["Access role", titleLabel(profile.role)],
            ["Organization", profile.organization],
            ["Assigned branch", profile.branch],
            [
                "Account status",
                profile.is_active
                    ? "Active"
                    : "Inactive"
            ]
        ];

        fields.forEach(([label, value]) => {

            const field = element("div");

            field.appendChild(
                element(
                    "small",
                    "",
                    label
                )
            );

            field.appendChild(
                element(
                    "strong",
                    "",
                    value
                )
            );

            container.appendChild(field);

        });

    }


    function renderSessions(sessions) {

        const container = $("sessionList");

        container.replaceChildren();

        if (!sessions.length) {

            container.appendChild(
                element(
                    "div",
                    "empty-state",
                    "No active sessions found."
                )
            );

            return;

        }

        sessions.forEach(session => {

            const record = element(
                "div",
                "session-record"
            );

            record.appendChild(
                element(
                    "div",
                    "session-icon",
                    "⊙"
                )
            );

            const details = element(
                "div",
                "session-details"
            );

            details.appendChild(
                element(
                    "strong",
                    "",
                    session.is_current
                        ? "Current session"
                        : "Authenticated session"
                )
            );

            details.appendChild(
                element(
                    "small",
                    "",
                    "Signed in: " +
                    formatDate(session.created_at)
                )
            );

            details.appendChild(
                element(
                    "small",
                    "",
                    "Expires: " +
                    formatDate(session.expires_at)
                )
            );

            if (session.is_current) {

                details.appendChild(
                    element(
                        "span",
                        "current-session",
                        "You are using this session"
                    )
                );

            }

            record.appendChild(details);

            const button = element(
                "button",
                "table-action deactivate",
                session.is_current
                    ? "Sign out"
                    : "Revoke session"
            );

            button.type = "button";

            button.addEventListener(
                "click",
                () => revokeSession(
                    session,
                    button
                )
            );

            record.appendChild(button);

            container.appendChild(record);

        });

    }


    async function loadAccount() {

        clearError("securityPageError");

        const button = $("refreshSessions");

        button.disabled = true;

        try {

            const data = await request(
                ACCOUNT_API
            );

            renderProfile(data.profile);

            renderSessions(data.sessions);

            return true;

        } catch (error) {

            showError(
                "securityPageError",
                error.message
            );

            return false;

        } finally {

            button.disabled = false;

        }

    }


    async function revokeSession(
        session,
        button
    ) {

        if (busy) {

            return;

        }

        const message = session.is_current
            ? "Sign out of your current session?"
            : "Revoke this authenticated session?";

        if (!window.confirm(message)) {

            return;

        }

        busy = true;

        button.disabled = true;

        clearError("securityPageError");

        try {

            const data = await request(
                `${ACCOUNT_API}/sessions/` +
                encodeURIComponent(session.id),
                "DELETE"
            );

            if (data.redirect) {

                window.location.replace("/login");

                return;

            }

            const loaded = await loadAccount();

            notify(
                loaded
                    ? "Session revoked successfully."
                    : "Session revoked. Refresh the list."
            );

        } catch (error) {

            showError(
                "securityPageError",
                error.message
            );

        } finally {

            busy = false;

            button.disabled = false;

        }

    }


    async function revokeAllSessions() {

        if (busy) {

            return;

        }

        if (!window.confirm(
            "Sign out of every active session?"
        )) {

            return;

        }

        busy = true;

        const button = $("revokeAllSessions");

        button.disabled = true;

        clearError("securityPageError");

        try {

            await request(
                `${ACCOUNT_API}/sessions/revoke-all`,
                "POST"
            );

            window.location.replace("/login");

        } catch (error) {

            showError(
                "securityPageError",
                error.message
            );

        } finally {

            busy = false;

            button.disabled = false;

        }

    }


    async function changePassword(event) {

        event.preventDefault();

        if (busy) {

            return;

        }

        clearError("passwordError");

        const current = $("currentPassword").value;

        const password = $("newPassword").value;

        const confirmation =
            $("confirmPassword").value;

        if (password !== confirmation) {

            showError(
                "passwordError",
                "New passwords do not match."
            );

            return;

        }

        if (current === password) {

            showError(
                "passwordError",
                "Choose a different new password."
            );

            return;

        }

        if (!window.confirm(
            "Change password and sign out all sessions?"
        )) {

            return;

        }

        busy = true;

        const form = event.currentTarget;

        const button = form.querySelector(
            'button[type="submit"]'
        );

        button.disabled = true;

        button.textContent = "Updating...";

        try {

            await request(
                `${ACCOUNT_API}/change-password`,
                "POST",
                {
                    current_password: current,
                    new_password: password
                },
                false
            );

            form.reset();

            window.location.replace("/login");

        } catch (error) {

            showError(
                "passwordError",
                error.message
            );

            $("currentPassword").value = "";

            $("currentPassword").focus();

        } finally {

            busy = false;

            button.disabled = false;

            button.textContent = "Update password";

        }

    }


    function initializeAccount() {

        $("changePasswordForm").addEventListener(
            "submit",
            changePassword
        );

        $("revokeAllSessions").addEventListener(
            "click",
            revokeAllSessions
        );

        $("refreshSessions").addEventListener(
            "click",
            () => {

                if (!busy) {

                    loadAccount();

                }

            }
        );

        document.querySelectorAll(
            "[data-security-toggle]"
        ).forEach(button => {

            button.addEventListener(
                "click",
                () => {

                    const input = $(
                        button.dataset.securityToggle
                    );

                    const hidden =
                        input.type === "password";

                    input.type = hidden
                        ? "text"
                        : "password";

                    button.textContent = hidden
                        ? "Hide"
                        : "Show";

                    button.setAttribute(
                        "aria-pressed",
                        String(hidden)
                    );

                }
            );

        });

        loadAccount();

    }


    if (mode === "security") {

        initializeSecurity();

    } else if (mode === "account") {

        initializeAccount();

    }

})();