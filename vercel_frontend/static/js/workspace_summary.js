(() => {
    'use strict';
    const panel = document.getElementById('workspaceSummary');
    if (!panel)
        return;
    const metrics = document.getElementById('workspaceMetrics'), pipeline = document.getElementById('workspacePipeline');
    const labels = {
        customers: 'Customers', projects_active: 'Active projects', tasks_overdue: 'Overdue tasks', appointments_pending: 'Appointments to review', followups_pending: 'Follow-ups to approve', leads_pending: 'Leads to approve'
    };
    function card(label, count) {
        const el = document.createElement('div');
        el.className = 'project-metric';
        const n = document.createElement('strong'), l = document.createElement('span');
        n.textContent = String(count);
        l.textContent = label;
        el.append(n, l);
        return el;
    }
    async function load() {
        metrics.textContent = 'Loading activity…';
        pipeline.replaceChildren();
        try {
            const r = await fetch(`/api/v1/integration/organizations/${encodeURIComponent(panel.dataset.org)}/workspace-summary`, { credentials: 'same-origin', cache: 'no-store' });
            if (!r.ok)
                throw Error('Activity summary unavailable. Retry after checking the backend.');
            const data = await r.json();
            metrics.replaceChildren(...Object.entries(labels).map(([key, label]) => card(label, data[key] ?? 0)));
            pipeline.replaceChildren(...['new', 'analyzing', 'matched', 'follow_up', 'qualified', 'approval_pending', 'assigned', 'converted', 'closed'].map(key => card(key.replaceAll('_', ' '), data.pipeline[key] ?? 0)));
        }
        catch (e) {
            metrics.textContent = e.message;
        }
    }
    document.getElementById('refreshWorkspaceSummary').addEventListener('click', load);
    load();
})();
