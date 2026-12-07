"use strict";
function monitorWorkspaceEnquiry(card, enquiry, summary, badge, matches) {
    let busy = false, loaded = false, timer, lastInventoryRefresh = 0;
    async function refresh() {
        if (!card.isConnected) {
            clearInterval(timer);
            return;
        }
        if (busy || document.hidden)
            return;
        busy = true;
        try {
            const data = await apiRequest(`${ENQUIRY_API}/${enquiry.id}/journey`);
            const op = data.operations;
            const assignment = op?.assignments?.find(a => a.status === "active");
            const stage = assignment ? "Specialist assigned" : op?.lead?.status ? `Review ${jLabel(op.lead.status)}` : data.lead_review ? `Review ${jLabel(data.lead_review.status)}` : data.follow_up ? `Follow-up ${jLabel(data.follow_up.status)}` : "Requirement received";
            badge.textContent = stage;
            if (op?.lead?.status === "approved" && !assignment)
                summary.title = "Waiting for a present, skilled and available employee. Staff can retry; eligible simulated leads also retry automatically.";
            else
                summary.removeAttribute("title");
            summary.textContent = stage + (assignment ? ` · ${assignment.employee_name}` : op?.lead?.status === "approved" ? " · Awaiting specialist" : "") + (data.appointments?.length ? ` · ${data.appointments.length} appointment request(s)` : "");
            if (!loaded) {
                const state = await apiRequest(`${ENQUIRY_API}/${enquiry.id}/automation`);
                if (state.status === "completed" || state.status === "not_scheduled") {
                    loaded = true;
                    lastInventoryRefresh = Date.now();
                    matches.querySelector("button")?.click();
                }
            }
            else if (Date.now() - lastInventoryRefresh >= 60000 && matches.offsetParent !== null && !matches.querySelector("button")?.disabled && !matches.contains(document.activeElement)) {
                lastInventoryRefresh = Date.now();
                matches.querySelector("button")?.click();
            }
        }
        catch (e) {
            if (e.status === 401) {
                clearInterval(timer);
                window.location.replace("/website/login");
            }
            else if (e.status === 404) {
                clearInterval(timer);
                summary.textContent = "This enquiry is no longer available. Refresh your workspace.";
            }
            else
                summary.textContent = "Live status temporarily unavailable. Retrying…";
        }
        finally {
            busy = false;
        }
    }
    setTimeout(refresh, 200);
    timer = setInterval(refresh, 12000);
}
document.addEventListener("DOMContentLoaded", () => {
    if (!document.querySelector(".workspace-page"))
        return;
    const tabs = document.querySelectorAll("[data-workspace-tab]");
    tabs.forEach(tab => tab.addEventListener("click", () => {
        tabs.forEach(t => {
            t.classList.toggle("selected", t === tab);
            t.setAttribute("aria-pressed", String(t === tab));
        });
        document.querySelectorAll("[data-workspace-panel]").forEach(p => p.hidden = p.dataset.workspacePanel !== tab.dataset.workspaceTab);
    }));
    const reset = document.getElementById("customerResetButton");
    apiRequest("/api/v1/customer/workspace/reset-availability").then(d => {
        document.getElementById("customerResetPanel").hidden = !d.enabled;
    }).catch(() => {
    });
    reset?.addEventListener("click", async () => {
        if (window.prompt("Permanently clear your development enquiries, messages, linked approvals, assignments and appointments? Your account and preferences stay. Type RESET to continue.") !== "RESET")
            return;
        reset.disabled = true;
        try {
            await apiRequest("/api/v1/customer/workspace/reset", "POST", { confirmation: "RESET" });
            window.location.reload();
        }
        catch (e) {
            document.getElementById("customerResetStatus").textContent = e.message;
            reset.disabled = false;
        }
    });
});
