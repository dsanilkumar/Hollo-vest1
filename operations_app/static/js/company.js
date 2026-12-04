(() => {

    "use strict";

    const $ = (id) => document.getElementById(id);

    const organizationSelect = $("organizationSelect");

    const state = {
        organizationId: null,
        data: null,
        requestVersion: 0,
        saving: false
    };

    let notificationTimer = null;


    function notify(message) {

        clearTimeout(notificationTimer);

        $("companyMessage").textContent = message;

        $("companyMessage").hidden = false;

        notificationTimer = setTimeout(() => {

            $("companyMessage").hidden = true;

        }, 4000);

    }


    function showError(id, message) {

        const element = $(id);

        element.textContent = message;

        element.hidden = false;

    }


    function clearError(id) {

        $(id).textContent = "";

        $(id).hidden = true;

    }


    function formatService(value) {

        return String(value)
            .replaceAll("_", " ")
            .replace(/\b\w/g, letter => (
                letter.toUpperCase()
            ));

    }


    function baseUrl(
        organizationId = state.organizationId
    ) {

        return (
            "/api/v1/browser/company/" +
            encodeURIComponent(organizationId)
        );

    }


    async function request(
        url,
        method = "GET",
        body = undefined
    ) {

        const options = {
            method,
            credentials: "same-origin",
            cache: "no-store"
        };

        if (body !== undefined) {

            options.headers = {
                "Content-Type": "application/json"
            };

            options.body = JSON.stringify(body);

        }

        const response = await fetch(
            url,
            options
        );

        if (response.status === 401) {

            window.location.replace("/login");

            throw new Error(
                "Your session has expired"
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
                    "Please check all required fields."
                );

            }

            if (typeof data.detail === "string") {

                throw new Error(data.detail);

            }

            throw new Error(
                "Unable to complete the request."
            );

        }

        return data;

    }


    function updateStatistics() {

        document.querySelectorAll(
            "[data-company-stat]"
        ).forEach(element => {

            const key = element.dataset.companyStat;

            element.textContent =
                state.data.stats[key] ?? 0;

        });

    }


    function createCell(row, value, className = "") {

        const cell = document.createElement("td");

        cell.textContent = String(value ?? "");

        if (className) {

            cell.className = className;

        }

        row.appendChild(cell);

        return cell;

    }


    function statusCell(row, active) {

        const cell = document.createElement("td");

        const status = document.createElement("span");

        status.className = active
            ? "record-status active"
            : "record-status inactive";

        status.textContent = active
            ? "Active"
            : "Inactive";

        cell.appendChild(status);

        row.appendChild(cell);

    }


    function actionCell(row, handler) {

        const cell = document.createElement("td");

        const button = document.createElement(
            "button"
        );

        button.type = "button";

        button.className = "table-action";

        button.textContent = "Edit";

        button.addEventListener(
            "click",
            handler
        );

        cell.appendChild(button);

        row.appendChild(cell);

    }


    function renderEmpty(
        container,
        columns,
        message
    ) {

        const row = document.createElement("tr");

        const cell = document.createElement("td");

        cell.colSpan = columns;

        cell.className = "empty-table";

        cell.textContent = message;

        row.appendChild(cell);

        container.appendChild(row);

    }


    function matchesStatus(item, filter) {

        if (filter === "active") {

            return item.is_active === true;

        }

        if (filter === "inactive") {

            return item.is_active === false;

        }

        return true;

    }


    function renderBranches() {

        if (!state.data) {

            return;

        }

        const query = $("branchSearch")
            .value
            .trim()
            .toLowerCase();

        const filter = $("branchFilter").value;

        const container = $("branchRows");

        container.replaceChildren();

        const branches = state.data.branches.filter(
            branch => {

                const searchText = [
                    branch.name,
                    branch.code,
                    branch.city,
                    branch.address
                ].join(" ").toLowerCase();

                return (
                    searchText.includes(query)
                    && matchesStatus(branch, filter)
                );

            }
        );

        if (!branches.length) {

            renderEmpty(
                container,
                6,
                "No matching branches found."
            );

            return;

        }

        branches.forEach(branch => {

            const row = document.createElement("tr");

            createCell(
                row,
                branch.name,
                "table-name"
            );

            createCell(row, branch.code);

            createCell(row, branch.city);

            createCell(row, branch.address);

            statusCell(
                row,
                branch.is_active
            );

            actionCell(
                row,
                () => openBranchDialog(branch)
            );

            container.appendChild(row);

        });

    }


    function renderDepartments() {

        if (!state.data) {

            return;

        }

        const query = $("departmentSearch")
            .value
            .trim()
            .toLowerCase();

        const filter = $("departmentFilter").value;

        const container = $("departmentRows");

        container.replaceChildren();

        const departments =
            state.data.departments.filter(
                department => {

                    const searchText = [
                        department.name,
                        department.code,
                        department.service_type,
                        formatService(
                            department.service_type
                        )
                    ].join(" ").toLowerCase();

                    return (
                        searchText.includes(query)
                        && matchesStatus(
                            department,
                            filter
                        )
                    );

                }
            );

        if (!departments.length) {

            renderEmpty(
                container,
                5,
                "No matching departments found."
            );

            return;

        }

        departments.forEach(department => {

            const row = document.createElement("tr");

            createCell(
                row,
                department.name,
                "table-name"
            );

            createCell(
                row,
                department.code
            );

            createCell(
                row,
                formatService(
                    department.service_type
                )
            );

            statusCell(
                row,
                department.is_active
            );

            actionCell(
                row,
                () => openDepartmentDialog(
                    department
                )
            );

            container.appendChild(row);

        });

    }


    async function loadCompany() {

        const organizationId =
            organizationSelect.value;

        const version = ++state.requestVersion;

        state.organizationId = organizationId;

        state.data = null;

        $("companyContent").hidden = true;

        $("pageLoading").hidden = false;

        clearError("pageError");

        if (!organizationId) {

            $("pageLoading").hidden = true;

            showError(
                "pageError",
                "No accessible organization found."
            );

            return;

        }

        try {

            const data = await request(
                baseUrl(organizationId)
            );

            if (version !== state.requestVersion) {

                return;

            }

            state.data = data;

            $("companyName").textContent =
                data.company.name;

            $("companySlug").textContent =
                data.company.slug;

            $("sidebarCompany").textContent =
                data.company.name;

            const selectedOption =
                organizationSelect.selectedOptions[0];

            if (selectedOption) {

                selectedOption.textContent =
                    data.company.name;

            }

            updateStatistics();

            renderBranches();

            renderDepartments();

            $("companyContent").hidden = false;

        } catch (error) {

            if (version === state.requestVersion) {

                showError(
                    "pageError",
                    error.message
                );

            }

        } finally {

            if (version === state.requestVersion) {

                $("pageLoading").hidden = true;

            }

        }

    }


    function openCompanyDialog() {

        if (!state.data || state.saving) {

            return;

        }

        clearError("companyFormError");

        $("companyNameInput").value =
            state.data.company.name;

        $("companyDialog").showModal();

    }


    function openBranchDialog(branch = null) {

        if (!state.data || state.saving) {

            return;

        }

        $("branchForm").reset();

        clearError("branchFormError");

        $("branchId").value =
            branch ? branch.id : "";

        $("branchDialogTitle").textContent =
            branch ? "Edit branch" : "Add branch";

        $("branchName").value =
            branch ? branch.name : "";

        $("branchCode").value =
            branch ? branch.code : "";

        $("branchCity").value =
            branch ? branch.city : "";

        $("branchAddress").value =
            branch ? branch.address : "";

        $("branchStatus").value =
            branch
                ? String(branch.is_active)
                : "true";

        $("branchStatusField").hidden = !branch;

        $("branchDialog").showModal();

    }


    function openDepartmentDialog(
        department = null
    ) {

        if (!state.data || state.saving) {

            return;

        }

        $("departmentForm").reset();

        clearError("departmentFormError");

        $("departmentId").value =
            department ? department.id : "";

        $("departmentDialogTitle").textContent =
            department
                ? "Edit department"
                : "Add department";

        $("departmentName").value =
            department ? department.name : "";

        $("departmentCode").value =
            department ? department.code : "";

        if (department) {

            $("departmentService").value =
                department.service_type;

        }

        $("departmentStatus").value =
            department
                ? String(department.is_active)
                : "true";

        $("departmentStatusField").hidden =
            !department;

        $("departmentDialog").showModal();

    }


    async function submitForm(
        event,
        dialogId,
        errorId,
        url,
        method,
        payload,
        successMessage
    ) {

        event.preventDefault();

        if (state.saving) {

            return;

        }

        state.saving = true;

        const form = event.currentTarget;

        const button = form.querySelector(
            'button[type="submit"]'
        );

        const originalText = button.textContent;

        button.disabled = true;

        button.textContent = "Saving...";

        organizationSelect.disabled = true;

        clearError(errorId);

        try {

            await request(
                url,
                method,
                payload
            );

            $(dialogId).close();

            await loadCompany();

            notify(successMessage);

        } catch (error) {

            showError(
                errorId,
                error.message
            );

        } finally {

            state.saving = false;

            organizationSelect.disabled = false;

            button.disabled = false;

            button.textContent = originalText;

        }

    }


    $("companyForm").addEventListener(
        "submit",
        event => {

            submitForm(
                event,
                "companyDialog",
                "companyFormError",
                baseUrl(),
                "PATCH",
                {
                    name: $("companyNameInput")
                        .value
                        .trim()
                },
                "Company information updated."
            );

        }
    );


    $("branchForm").addEventListener(
        "submit",
        event => {

            const id = $("branchId").value;

            const payload = {
                name: $("branchName").value.trim(),
                code: $("branchCode")
                    .value
                    .trim()
                    .toUpperCase(),
                city: $("branchCity").value.trim(),
                address: $("branchAddress")
                    .value
                    .trim()
            };

            if (id) {

                payload.is_active =
                    $("branchStatus").value === "true";

            }

            if (id && !payload.is_active) {

                if (!window.confirm(
                    "Deactivate this branch?"
                )) {

                    event.preventDefault();

                    return;

                }

            }

            submitForm(
                event,
                "branchDialog",
                "branchFormError",
                baseUrl() + "/branches" +
                    (
                        id
                            ? "/" + encodeURIComponent(id)
                            : ""
                    ),
                id ? "PATCH" : "POST",
                payload,
                id
                    ? "Branch updated successfully."
                    : "Branch created successfully."
            );

        }
    );


    $("departmentForm").addEventListener(
        "submit",
        event => {

            const id = $("departmentId").value;

            const payload = {
                name: $("departmentName")
                    .value
                    .trim(),
                code: $("departmentCode")
                    .value
                    .trim()
                    .toUpperCase(),
                service_type:
                    $("departmentService").value
            };

            if (id) {

                payload.is_active =
                    $("departmentStatus").value
                    === "true";

            }

            if (id && !payload.is_active) {

                if (!window.confirm(
                    "Deactivate this department?"
                )) {

                    event.preventDefault();

                    return;

                }

            }

            submitForm(
                event,
                "departmentDialog",
                "departmentFormError",
                baseUrl() + "/departments" +
                    (
                        id
                            ? "/" + encodeURIComponent(id)
                            : ""
                    ),
                id ? "PATCH" : "POST",
                payload,
                id
                    ? "Department updated successfully."
                    : "Department created successfully."
            );

        }
    );


    document.querySelectorAll(
        "[data-close]"
    ).forEach(button => {

        button.addEventListener("click", () => {

            if (!state.saving) {

                $(button.dataset.close).close();

            }

        });

    });


    document.querySelectorAll(
        ".management-dialog"
    ).forEach(dialog => {

        dialog.addEventListener("cancel", event => {

            if (state.saving) {

                event.preventDefault();

            }

        });

    });


    ["branchCode", "departmentCode"].forEach(id => {

        $(id).addEventListener("input", event => {

            event.target.value =
                event.target.value.toUpperCase();

        });

        $(id).pattern = "[A-Z0-9_\\-]+";

    });


    $("editCompanyButton").addEventListener(
        "click",
        openCompanyDialog
    );


    $("addBranchButton").addEventListener(
        "click",
        () => openBranchDialog()
    );


    $("addDepartmentButton").addEventListener(
        "click",
        () => openDepartmentDialog()
    );


    $("branchSearch").addEventListener(
        "input",
        renderBranches
    );


    $("branchFilter").addEventListener(
        "change",
        renderBranches
    );


    $("departmentSearch").addEventListener(
        "input",
        renderDepartments
    );


    $("departmentFilter").addEventListener(
        "change",
        renderDepartments
    );


    organizationSelect.addEventListener(
        "change",
        loadCompany
    );


    loadCompany();

})();