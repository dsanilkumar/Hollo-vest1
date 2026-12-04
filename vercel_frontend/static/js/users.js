(() => {

    "use strict";

    const $ = id => document.getElementById(id);

    const API = "/api/v1/browser/users";

    const state = {
        data: null,
        saving: false,
        loading: false
    };

    let notificationTimer = null;


    function roleLabel(role) {

        return String(role)
            .replaceAll("_", " ")
            .replace(/\b\w/g, letter =>
                letter.toUpperCase()
            );

    }


    function notify(message) {

        clearTimeout(notificationTimer);

        $("usersMessage").textContent = message;

        $("usersMessage").hidden = false;

        notificationTimer = setTimeout(() => {

            $("usersMessage").hidden = true;

        }, 4000);

    }


    function showError(id, message) {

        $(id).textContent = message;

        $(id).hidden = false;

    }


    function clearError(id) {

        $(id).textContent = "";

        $(id).hidden = true;

    }


    async function request(
        url,
        method = "GET",
        payload = undefined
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

        if (response.status === 401) {

            window.location.replace("/login");

            throw new Error(
                "Your session has expired."
            );

        }

        let data = {};

        try {

            data = await response.json();

        } catch {

            data = {};

        }

        if (!response.ok) {

            if (response.status === 422) {

                throw new Error(
                    "Please check the required fields."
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


    function addOption(
        select,
        value,
        label
    ) {

        select.appendChild(
            new Option(
                label,
                value
            )
        );

    }


    function updateStatistics() {

        document.querySelectorAll(
            "[data-user-stat]"
        ).forEach(item => {

            item.textContent =
                state.data.stats[
                    item.dataset.userStat
                ] ?? 0;

        });

    }


    function updateBranchFilter() {

        const filter = $("userBranchFilter");

        const previous = filter.value;

        filter.replaceChildren();

        addOption(
            filter,
            "all",
            "All branches"
        );

        addOption(
            filter,
            "unassigned",
            "Not assigned"
        );

        const companies = new Map(
            state.data.organizations.map(
                organization => [
                    organization.id,
                    organization.name
                ]
            )
        );

        state.data.branches.forEach(branch => {

            const company =
                companies.get(
                    branch.organization_id
                ) || "";

            const label =
                state.data.current_role === "super_admin"
                    ? `${company} / ${branch.name}`
                    : branch.name;

            addOption(
                filter,
                branch.id,
                label
            );

        });

        const exists = Array.from(
            filter.options
        ).some(option => (
            option.value === previous
        ));

        filter.value = exists
            ? previous
            : "all";

    }


    function formatLoginDate(value) {

        if (!value) {

            return "Never signed in";

        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {

            return "Unavailable";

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


    function createAction(
        label,
        className,
        handler
    ) {

        const button = element(
            "button",
            `table-action ${className}`,
            label
        );

        button.type = "button";

        button.addEventListener(
            "click",
            handler
        );

        return button;

    }


    function renderUsers() {

        if (!state.data) {

            return;

        }

        const query = $("userSearch")
            .value
            .trim()
            .toLowerCase();

        const role = $("roleFilter").value;

        const branch = $("userBranchFilter").value;

        const status = $("userStatusFilter").value;

        const users = state.data.users.filter(user => {

            const searchable = [
                user.full_name,
                user.email,
                user.organization_name,
                user.branch_name,
                roleLabel(user.role)
            ].join(" ").toLowerCase();

            const matchesRole =
                role === "all"
                || user.role === role;

            const matchesBranch =
                branch === "all"
                || (
                    branch === "unassigned"
                    && user.branch_id === null
                )
                || user.branch_id === branch;

            const matchesStatus =
                status === "all"
                || (
                    status === "active"
                    && user.is_active
                )
                || (
                    status === "inactive"
                    && !user.is_active
                );

            return (
                searchable.includes(query)
                && matchesRole
                && matchesBranch
                && matchesStatus
            );

        });

        $("visibleUserCount").textContent =
            `${users.length} of ` +
            `${state.data.users.length} accounts`;

        const container = $("userRows");

        container.replaceChildren();

        if (!users.length) {

            const row = document.createElement("tr");

            const cell = element(
                "td",
                "empty-table",
                "No matching user accounts found."
            );

            cell.colSpan = 6;

            row.appendChild(cell);

            container.appendChild(row);

            return;

        }

        users.forEach(user => {

            const row = document.createElement("tr");

            const identityCell =
                document.createElement("td");

            const identity = element(
                "div",
                "user-identity"
            );

            const initial = user.full_name
                .charAt(0)
                .toUpperCase();

            identity.appendChild(
                element(
                    "div",
                    "user-avatar",
                    initial
                )
            );

            const identityInfo = element(
                "div",
                "user-identity-info"
            );

            identityInfo.appendChild(
                element(
                    "strong",
                    "",
                    user.full_name
                )
            );

            identityInfo.appendChild(
                element(
                    "small",
                    "",
                    user.email
                )
            );

            identity.appendChild(identityInfo);

            identityCell.appendChild(identity);

            row.appendChild(identityCell);

            const roleCell =
                document.createElement("td");

            roleCell.appendChild(
                element(
                    "span",
                    `user-role ${user.role}`,
                    roleLabel(user.role)
                )
            );

            row.appendChild(roleCell);

            const locationCell = element(
                "td",
                "user-location"
            );

            locationCell.appendChild(
                element(
                    "strong",
                    "",
                    user.organization_name
                )
            );

            locationCell.appendChild(
                element(
                    "small",
                    "",
                    user.branch_name
                )
            );

            row.appendChild(locationCell);

            const statusCell =
                document.createElement("td");

            statusCell.appendChild(
                element(
                    "span",
                    user.is_active
                        ? "record-status active"
                        : "record-status inactive",
                    user.is_active
                        ? "Active"
                        : "Inactive"
                )
            );

            row.appendChild(statusCell);

            row.appendChild(
                element(
                    "td",
                    "",
                    formatLoginDate(
                        user.last_login_at
                    )
                )
            );

            const actionCell =
                document.createElement("td");

            const actions = element(
                "div",
                "user-actions"
            );

            if (user.can_manage) {

                actions.appendChild(
                    createAction(
                        user.is_active
                            ? "Deactivate"
                            : "Activate",
                        user.is_active
                            ? "deactivate"
                            : "activate",
                        () => changeStatus(user)
                    )
                );

                actions.appendChild(
                    createAction(
                        "Reset password",
                        "",
                        () => openResetDialog(user)
                    )
                );

            } else {

                actions.appendChild(
                    element(
                        "span",
                        "protected-label",
                        user.is_current_user
                            ? "Your account"
                            : "Protected account"
                    )
                );

            }

            actionCell.appendChild(actions);

            row.appendChild(actionCell);

            container.appendChild(row);

        });

    }


    async function loadUsers() {

        if (state.loading) {

            return false;

        }

        state.loading = true;

        $("reloadUsersButton").disabled = true;

        $("usersLoading").hidden = false;

        clearError("usersPageError");

        try {

            state.data = await request(API);

            updateStatistics();

            updateBranchFilter();

            renderUsers();

            $("usersContent").hidden = false;

            return true;

        } catch (error) {

            showError(
                "usersPageError",
                error.message
            );

            return false;

        } finally {

            state.loading = false;

            $("usersLoading").hidden = true;

            $("reloadUsersButton").disabled = false;

        }

    }


    function updateBranchOptions() {

        const organizationId =
            $("newUserOrganization").value;

        const role = $("newUserRole").value;

        const branchSelect = $("newUserBranch");

        branchSelect.replaceChildren();

        const branchRequired =
            role !== "company_admin";

        branchSelect.required = branchRequired;

        addOption(
            branchSelect,
            "",
            branchRequired
                ? "Select branch"
                : "Not assigned"
        );

        state.data.branches
            .filter(branch => (
                branch.is_active
                && branch.organization_id
                === organizationId
            ))
            .forEach(branch => {

                addOption(
                    branchSelect,
                    branch.id,
                    `${branch.name} (${branch.code})`
                );

            });

    }


    function resetPasswordVisibility(dialogId) {

        const dialog = $(dialogId);

        dialog.querySelectorAll(
            "[data-password-toggle]"
        ).forEach(button => {

            const input = $(
                button.dataset.passwordToggle
            );

            input.type = "password";

            button.textContent = "Show";

        });

    }


    function openAddDialog() {

        if (
            state.saving
            || state.loading
            || !state.data
        ) {

            return;

        }

        if (!state.data.organizations.length) {

            notify(
                "No active organizations available."
            );

            return;

        }

        $("addUserForm").reset();

        resetPasswordVisibility(
            "addUserDialog"
        );

        clearError("addUserError");

        const roleSelect = $("newUserRole");

        roleSelect.replaceChildren();

        state.data.available_roles.forEach(role => {

            addOption(
                roleSelect,
                role,
                roleLabel(role)
            );

        });

        roleSelect.value = "employee";

        const organizationSelect =
            $("newUserOrganization");

        organizationSelect.replaceChildren();

        state.data.organizations.forEach(company => {

            addOption(
                organizationSelect,
                company.id,
                company.name
            );

        });

        updateBranchOptions();

        $("addUserDialog").showModal();

    }


    function openResetDialog(user) {

        if (state.saving || !user.can_manage) {

            return;

        }

        $("resetPasswordForm").reset();

        resetPasswordVisibility(
            "resetPasswordDialog"
        );

        clearError("resetPasswordError");

        $("resetUserId").value = user.id;

        $("resetUserName").textContent =
            user.full_name;

        $("resetPasswordDialog").showModal();

    }


    async function submitAction(
        event,
        dialogId,
        errorId,
        url,
        method,
        payload,
        message
    ) {

        event.preventDefault();

        if (state.saving || state.loading) {

            return;

        }

        state.saving = true;

        const form = event.currentTarget;

        const button = form.querySelector(
            'button[type="submit"]'
        );

        const originalText =
            button.textContent;

        button.disabled = true;

        button.textContent = "Saving...";

        clearError(errorId);

        try {

            await request(
                url,
                method,
                payload
            );

            form.reset();

            resetPasswordVisibility(dialogId);

            $(dialogId).close();

            const refreshed = await loadUsers();

            notify(
                refreshed
                    ? message
                    : message + " Refresh the directory."
            );

        } catch (error) {

            showError(
                errorId,
                error.message
            );

        } finally {

            state.saving = false;

            button.disabled = false;

            button.textContent = originalText;

        }

    }


    async function changeStatus(user) {

        if (
            state.saving
            || state.loading
            || !user.can_manage
        ) {

            return;

        }

        const activate = !user.is_active;

        const message = activate
            ? `Activate ${user.full_name}?`
            : `Deactivate ${user.full_name}? ` +
              `All existing sessions will be revoked.`;

        if (!window.confirm(message)) {

            return;

        }

        state.saving = true;

        clearError("usersPageError");

        try {

            await request(
                `${API}/${encodeURIComponent(user.id)}/status`,
                "PATCH",
                {
                    is_active: activate
                }
            );

            const refreshed = await loadUsers();

            const successMessage = activate
                ? "Account activated successfully."
                : "Account deactivated successfully.";

            notify(
                refreshed
                    ? successMessage
                    : successMessage + " Refresh the directory."
            );

        } catch (error) {

            showError(
                "usersPageError",
                error.message
            );

        } finally {

            state.saving = false;

        }

    }


    $("addUserForm").addEventListener(
        "submit",
        event => {

            const payload = {
                full_name: $("newUserName")
                    .value.trim(),

                email: $("newUserEmail")
                    .value.trim(),

                password: $("newUserPassword")
                    .value,

                role: $("newUserRole")
                    .value,

                organization_id:
                    $("newUserOrganization")
                        .value || null,

                branch_id:
                    $("newUserBranch")
                        .value || null
            };

            submitAction(
                event,
                "addUserDialog",
                "addUserError",
                API,
                "POST",
                payload,
                "User account created successfully."
            );

        }
    );


    $("resetPasswordForm").addEventListener(
        "submit",
        event => {

            event.preventDefault();

            const password =
                $("resetNewPassword").value;

            const confirmation =
                $("resetConfirmPassword").value;

            if (password !== confirmation) {

                showError(
                    "resetPasswordError",
                    "Passwords do not match."
                );

                return;

            }

            const userId = encodeURIComponent(
                $("resetUserId").value
            );

            submitAction(
                event,
                "resetPasswordDialog",
                "resetPasswordError",
                `${API}/${userId}/reset-password`,
                "POST",
                {
                    new_password: password
                },
                "Password reset. Previous sessions revoked."
            );

        }
    );


    document.querySelectorAll(
        "[data-user-close]"
    ).forEach(button => {

        button.addEventListener("click", () => {

            if (state.saving) {

                return;

            }

            $(button.dataset.userClose).close();

        });

    });


    document.querySelectorAll(
        ".management-dialog"
    ).forEach(dialog => {

        dialog.addEventListener(
            "cancel",
            event => {

                if (state.saving) {

                    event.preventDefault();

                }

            }
        );

        dialog.addEventListener(
            "close",
            () => {

                dialog.querySelectorAll(
                    "input[type='password'], " +
                    "[autocomplete='new-password']"
                ).forEach(input => {

                    input.value = "";

                });

                resetPasswordVisibility(
                    dialog.id
                );

            }
        );

    });


    document.querySelectorAll(
        "[data-password-toggle]"
    ).forEach(button => {

        button.addEventListener("click", () => {

            const input = $(
                button.dataset.passwordToggle
            );

            const hidden =
                input.type === "password";

            input.type = hidden
                ? "text"
                : "password";

            button.textContent = hidden
                ? "Hide"
                : "Show";

        });

    });


    $("addUserButton").addEventListener(
        "click",
        openAddDialog
    );


    $("reloadUsersButton").addEventListener(
        "click",
        () => {

            if (!state.saving) {

                loadUsers();

            }

        }
    );


    $("newUserOrganization").addEventListener(
        "change",
        updateBranchOptions
    );


    $("newUserRole").addEventListener(
        "change",
        updateBranchOptions
    );


    $("userSearch").addEventListener(
        "input",
        renderUsers
    );


    [
        "roleFilter",
        "userBranchFilter",
        "userStatusFilter"
    ].forEach(id => {

        $(id).addEventListener(
            "change",
            renderUsers
        );

    });


    loadUsers();

})();