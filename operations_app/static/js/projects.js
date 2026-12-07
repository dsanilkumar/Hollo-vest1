(() => {
    'use strict';
    const $ = id => document.getElementById(id), org = $('integratedOrg');
    if (!org)
        return;
    const root = $('projectList'), info = $('integrationStatus');
    let records = [], employees = [], customers = [], busy = false;
    const node = (tag, text = '', cls = '') => {
        const x = document.createElement(tag);
        x.textContent = text;
        if (cls)
            x.className = cls;
        return x;
    };
    const button = (text, cls = 'outline-button') => {
        const x = node('button', text, cls);
        x.type = 'button';
        return x;
    };
    const nice = s => String(s || '').replaceAll('_', ' ');
    const local = v => {
        if (!v)
            return '';
        const d = new Date(v);
        return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    };
    const date = v => v ? new Date(v).toLocaleString('en-IN') : 'Not set';
    const base = () => `/api/v1/integration/organizations/${encodeURIComponent(org.value)}`;
    async function api(path, method = 'GET', data) {
        const r = await fetch(path.startsWith('/api/') ? path : base() + path, {
            method, credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json', ...(data ? { 'Content-Type': 'application/json' } : {}) }, body: data ? JSON.stringify(data) : undefined
        });
        if (r.status === 401) {
            location.assign('/login');
            throw Error('Sign in required');
        }
        const x = await r.json();
        if (!r.ok)
            throw Error(typeof x.detail === 'string' ? x.detail : 'Check the form fields.');
        return x;
    }
    async function run(fn) {
        if (busy)
            return;
        busy = true;
        try {
            await fn();
        }
        catch (e) {
            info.textContent = e.message;
        }
        finally {
            busy = false;
        }
    }
    function label(parent, text, input) {
        const x = node('label', text);
        x.append(input);
        parent.append(x);
        return input;
    }
    function input(parent, title, name, value = '', type = 'text') {
        const x = node('input');
        x.name = name;
        x.type = type;
        x.value = value;
        return label(parent, title, x);
    }
    function select(parent, title, name, choices, value) {
        const x = node('select');
        x.name = name;
        for (const [v, t] of choices)
            x.add(new Option(t, v));
        x.value = value;
        return label(parent, title, x);
    }
    function taskForm(project, task) {
        const f = node('form', '', 'intake-form project-task-form'), t = task || {};
        const title = input(f, 'Task title', 'title', t.title || '');
        title.required = true;
        title.maxLength = 150;
        const notes = node('textarea', t.description || '');
        notes.name = 'description';
        notes.maxLength = 3000;
        label(f, 'Work details', notes);
        const choices = [['', 'Unassigned'], ...employees.map(e => [e.id, e.name])];
        if (t.employee_id && !employees.some(e => e.id === t.employee_id))
            choices.push([t.employee_id, 'Previously assigned (inactive)']);
        select(f, 'Assigned employee', 'employee_id', choices, t.employee_id || '');
        input(f, 'Due date', 'due_date', local(t.due_date), 'datetime-local');
        const state = select(f, 'Status', 'status', [['todo', 'To do'], ['in_progress', 'In progress'], ['blocked', 'Blocked'], ['done', 'Done']], t.status || 'todo');
        const progress = input(f, 'Progress (%)', 'progress', t.progress ?? 0, 'number');
        progress.min = 0;
        progress.max = 100;
        progress.required = true;
        state.addEventListener('change', () => {
            if (state.value === 'done')
                progress.value = 100;
            else if (Number(progress.value) === 100)
                progress.value = 99;
        });
        const submit = node('button', task ? 'Save task' : 'Add task', 'action-button');
        submit.type = 'submit';
        f.append(submit);
        f.addEventListener('submit', e => {
            e.preventDefault();
            run(async () => {
                const data = Object.fromEntries(new FormData(f));
                data.employee_id = data.employee_id || null;
                data.due_date = data.due_date ? new Date(data.due_date).toISOString() : null;
                data.progress = Number(data.progress);
                await api(`/projects/${project.id}/tasks` + (task ? `/${task.id}` : ''), task ? 'PUT' : 'POST', data);
                await load();
                info.textContent = 'Task saved.';
            });
        });
        return f;
    }
    function render() {
        root.replaceChildren();
        const filtered = records.filter(p => !$('projectFilter').value || p.status === $('projectFilter').value);
        if (!filtered.length)
            root.append(node('p', 'No projects in this view.', 'intake-empty'));
        for (const p of filtered) {
            const card = node('article', '', 'intake-panel');
            const head = node('div', '', 'intake-heading');
            head.append(node('h3', p.title), node('span', nice(p.status), 'intake-pill'));
            card.append(head, node('p', `${nice(p.service)} · Target: ${date(p.due_date)} · ${customers.find(c => c.id === p.customer_id)?.full_name || 'Customer not shown / unlinked'}`), node('p', p.description || 'No scope recorded.'));
            const progress = node('progress');
            progress.max = 100;
            progress.value = p.progress;
            card.append(node('p', `${p.progress}% average task progress · ${p.tasks.filter(t => t.status === 'done').length}/${p.tasks.length} tasks completed`), progress);
            const actions = node('div', '', 'intake-actions');
            const state = select(actions, 'Project status', 'status', [['planned', 'Planned'], ['active', 'Active'], ['on_hold', 'On hold'], ['completed', 'Completed']], p.status), save = button('Save status');
            save.addEventListener('click', () => run(async () => {
                await api(`/projects/${p.id}`, 'PATCH', { status: state.value });
                await load();
                info.textContent = 'Project status saved.';
            }));
            actions.append(save);
            card.append(actions, node('h4', 'Tasks'));
            for (const t of p.tasks) {
                const task = node('details', '', 'project-task');
                const overdue = t.status !== 'done' && t.due_date && new Date(t.due_date) < new Date();
                task.append(node('summary', `${t.title} · ${nice(t.status)} · ${t.progress}%${overdue ? ' · OVERDUE' : ''}`), node('p', `${employees.find(e => e.id === t.employee_id)?.name || 'Unassigned / inactive'} · Due: ${date(t.due_date)}`), node('p', t.description));
                if (p.status !== 'completed')
                    task.append(taskForm(p, t));
                card.append(task);
            }
            if (p.status !== 'completed') {
                const d = node('details', '', 'project-task');
                d.append(node('summary', 'Add a task'), taskForm(p));
                card.append(d);
            }
            root.append(card);
        }
    }
    async function load() {
        info.textContent = 'Loading projects…';
        const [data, opts, contacts] = await Promise.all([api('/projects'), api(`/api/v1/business/organizations/${encodeURIComponent(org.value)}/options`), api('/customers?limit=100')]);
        records = data.records;
        employees = opts.employees;
        customers = contacts.records;
        const c = $('projectCustomer');
        c.replaceChildren(new Option('No linked customer', ''));
        for (const r of customers)
            c.add(new Option(r.full_name + ' · ' + r.phone, r.id));
        const summary = $('projectSummary');
        summary.replaceChildren();
        for (const [label, count] of [['Projects shown', records.length], ['Active', records.filter(p => p.status === 'active').length], ['Completed', records.filter(p => p.status === 'completed').length], ['Blocked tasks', records.flatMap(p => p.tasks).filter(t => t.status === 'blocked').length]]) {
            const b = node('div', '', 'project-metric');
            b.append(node('strong', String(count)), node('span', label));
            summary.append(b);
        }
        render();
        info.textContent = 'Projects loaded (latest 200; customer selector first 100).';
    }
    $('projectFilter').addEventListener('change', render);
    $('refreshProjects').addEventListener('click', () => run(load));
    org.addEventListener('change', () => run(load));
    $('projectForm').addEventListener('submit', e => {
        e.preventDefault();
        run(async () => {
            const data = Object.fromEntries(new FormData(e.target));
            data.customer_id = data.customer_id || null;
            data.due_date = data.due_date ? new Date(data.due_date).toISOString() : null;
            await api('/projects', 'POST', data);
            e.target.reset();
            await load();
            info.textContent = 'Project created.';
        });
    });
    run(load);
})();
