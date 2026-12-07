(() => {
    'use strict';
    const byId = id => document.getElementById(id);
    const org = byId('integratedOrg');
    if (!org)
        return;
    const out = byId('integrationStatus');
    let options = {}, busy = false;
    const el = (tag, text = '', cls = '') => {
        const x = document.createElement(tag);
        x.textContent = text;
        if (cls)
            x.className = cls;
        return x;
    };
    const setStatus = text => {
        out.textContent = text;
    };
    const base = () => `/api/v1/integration/organizations/${encodeURIComponent(org.value)}`;
    async function api(path, method = 'GET', data = null) {
        const headers = { Accept: 'application/json' };
        if (data !== null)
            headers['Content-Type'] = 'application/json';
        const resp = await fetch(path, {
            method, credentials: 'same-origin', cache: 'no-store', headers, body: data !== null ? JSON.stringify(data) : undefined
        });
        if (resp.status === 401) {
            location.replace('/login');
            throw new Error('Sign in required');
        }
        const result = await resp.json();
        if (!resp.ok)
            throw new Error(typeof result.detail === 'string' ? result.detail : 'Invalid or missing input');
        return result;
    }
    function selectField(form, label, items, selected = null) {
        const lab = el('label', label), select = el('select');
        select.add(new Option('Choose…', ''));
        for (const item of items || [])
            select.add(new Option(item.name, item.id));
        select.value = selected || ((items || []).length === 1 ? items[0].id : '');
        select.required = true;
        lab.append(select);
        form.append(lab);
        return select;
    }
    function button(text, cls = 'action-button') {
        const b = el('button', text, cls);
        b.type = 'button';
        return b;
    }
    async function guarded(fn) {
        if (busy)
            return;
        busy = true;
        try {
            await fn();
        }
        catch (e) {
            setStatus(e.message);
        }
        finally {
            busy = false;
        }
    }
    async function load() {
        setStatus('Loading customer requests…');
        options = await api(`/api/v1/business/organizations/${encodeURIComponent(org.value)}/options`);
        const root = byId('customerRequests');
        if (!root) {
            setStatus('Ready for customer lookup.');
            return;
        }
        const { records: all } = await api(base() + '/appointments');
        root.replaceChildren();
        const filter = byId('appointmentFilter');
        const records = filter && filter.value ? all.filter(r => r.status === filter.value) : all;
        const counts = byId('appointmentCounts');
        if (counts)
            counts.textContent = `${all.filter(r => r.status === 'requested').length} awaiting decision · ${all.filter(r => r.status === 'confirmed').length} confirmed (loaded records)`;
        if (!records.length)
            root.append(el('p', 'No appointment requests in your scope.'));
        for (const r of records.sort((a, b) => new Date(a.preferred_at) - new Date(b.preferred_at))) {
            const card = el('article', '', 'integration-card');
            card.append(el('p', r.status + (r.appointment_status ? ' · ' + r.appointment_status : ''), 'status-label'), el('h3', r.customer_name + ' — ' + r.mode.replaceAll('_', ' ')), el('p', new Date(r.preferred_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) + ' IST · ' + (r.location || 'Location not specified')), el('p', r.requirement_text, 'muted-text'), el('p', r.note || '', 'muted-text'));
            if (r.status === 'requested') {
                const form = el('form', '', 'integration-form');
                const branch = selectField(form, 'Branch', options.branches, r.suggested_branch_id);
                const employee = selectField(form, 'Employee (required to confirm)', []);
                employee.required = false;
                const syncEmployees = () => {
                    employee.replaceChildren(new Option('Choose…', ''));
                    for (const e of options.employees || []) {
                        if (e.branch_id === branch.value)
                            employee.add(new Option(e.name, e.id));
                    }
                    if (employee.options.length === 2)
                        employee.selectedIndex = 1;
                };
                branch.addEventListener('change', syncEmployees);
                syncEmployees();
                const duration = el('input');
                duration.type = 'number';
                duration.min = '15';
                duration.max = '180';
                duration.value = '30';
                const dl = el('label', 'Duration in minutes');
                dl.append(duration);
                form.append(dl);
                const note = el('textarea');
                note.maxLength = 1000;
                const nl = el('label', 'Decision note');
                nl.append(note);
                form.append(nl);
                const actions = el('div', '', 'integration-actions');
                const approve = button('Confirm and schedule'), decline = button('Decline request', 'outline-button');
                const decide = decision => guarded(async () => {
                    if (!branch.value || decision === 'confirmed' && !employee.value)
                        throw new Error('Choose the branch and an employee for confirmation.');
                    await api(base() + `/appointments/${r.id}/decision`, 'POST', {
                        decision, branch_id: branch.value, employee_id: employee.value || null, duration_minutes: Number(duration.value), note: note.value
                    });
                    await load();
                    setStatus('Appointment ' + decision + '.');
                });
                approve.addEventListener('click', () => decide('confirmed'));
                decline.addEventListener('click', () => decide('declined'));
                actions.append(approve, decline);
                form.append(actions);
                form.addEventListener('submit', e => e.preventDefault());
                const detail = el('details');
                detail.append(el('summary', 'Review and decide'), form);
                card.append(detail);
            }
            root.append(card);
        }
        setStatus('Loaded ' + records.length + ' appointment requests.');
    }
    byId('appointmentFilter')?.addEventListener('change', () => guarded(load));
    byId('refreshRequests')?.addEventListener('click', () => guarded(load));
    org.addEventListener('change', () => guarded(async () => {
        byId('customerLookup')?.replaceChildren();
        await load();
    }));
    byId('lookupCustomer')?.addEventListener('submit', e => {
        e.preventDefault();
        guarded(async () => {
            const contact = byId('customerEmail').value.trim();
            const result = await api(base() + '/customer-lookup', 'POST', contact.includes('@') ? { email: contact } : { phone: contact });
            const root = byId('customerLookup');
            root.replaceChildren();
            root.append(el('h3', result.full_name));
            const form = el('form', '', 'integration-form');
            const enquiry = selectField(form, 'Existing enquiry', result.enquiries.map(q => ({ id: q.id, name: (q.service_type || 'Service') + ' — ' + q.requirement_text.slice(0, 130) })));
            const branch = selectField(form, 'Arrival branch', options.branches);
            const check = button('Confirm arrival and match employee');
            check.addEventListener('click', () => guarded(async () => {
                if (!enquiry.value || !branch.value)
                    throw new Error('Select an enquiry and branch.');
                const result2 = await api(base() + '/check-in', 'POST', {
                    customer_id: result.id, enquiry_id: enquiry.value, branch_id: branch.value
                });
                setStatus(result2.assignment_id ? 'Customer checked in and assigned.' : 'Customer checked in; waiting for an eligible employee.');
                root.replaceChildren(el('p', 'See Reception and Assignments for the recorded visit.'));
            }));
            form.append(check);
            form.addEventListener('submit', e => e.preventDefault());
            root.append(form);
        });
    });
    guarded(load);
})();
