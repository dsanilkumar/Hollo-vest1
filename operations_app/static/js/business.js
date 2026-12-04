(() => {
    'use strict';

    const $ = id => document.getElementById(id);

    const module = document.body.dataset.module;
    const role = document.body.dataset.role;

    const admin = ['super_admin', 'company_admin'].includes(role);
    const leader = admin || role === 'team_leader';
    const desk = leader || role === 'receptionist';

    const services = [
        'real_estate',
        'interiors',
        'construction',
        'renovation',
        'architecture',
        'consultation',
        'other'
    ];

    const label = v => String(v ?? '')
        .replaceAll('_', ' ')
        .replace(/\b\w/g, c => c.toUpperCase());

    const mk = (tag, text = '', cls = '') => {
        const e = document.createElement(tag);
        e.textContent = String(text ?? '');
        if (cls) e.className = cls;
        return e;
    };

    const field = (key, title, type = 'text', extra = {}) => ({
        key,
        title,
        type,
        ...extra
    });

    const choice = (key, title, options, extra = {}) =>
        field(key, title, 'select', {
            options,
            ...extra
        });

    const lookup = (key, title, source) =>
        choice(key, title, source, {
            required: true
        });

    const required = {
        required: true
    };

    const configs = {
        inventory: {
            path: 'inventory',
            add: 'Add inventory',
            columns: [
                'code',
                'title',
                'service',
                'city',
                'locality',
                'area_sqft',
                'price_inr',
                'transaction_type',
                'price_basis',
                'availability',
                'verified_at',
                'is_active'
            ],
            fields: [
                field('code', 'Unique item code', 'text', required),
                field('title', 'Title', 'text', required),
                choice('service', 'Service', services, required),
                field('city', 'City'),
                field('locality', 'Locality'),
                field('property_type', 'Property / package type'),
                choice('transaction_type', 'Property transaction (leave blank for services)', ['purchase','rent'], {default: ''}),
                field('bedrooms', 'Bedrooms (optional)', 'number', {min: 1, step: 1}),
                field('area_sqft', 'Area (sq ft)', 'number', {
                    min: 0.01,
                    step: 0.01
                }),
                choice('price_basis', 'Price basis (required for customer matching)', ['total','monthly'], {default: ''}),
                field('price_inr', 'Total price or monthly rent (INR)', 'number', {
                    min: 0,
                    step: 0.01
                }),
                choice('availability', 'Availability', [
                    'unavailable',
                    'available',
                    'reserved'
                ]),
                field('description', 'Description', 'textarea'),
                field('is_active', 'Active', 'checkbox', {
                    default: true
                }),
                field(
                    'verified',
                    'I confirm this item is verified now',
                    'checkbox'
                )
            ]
        },

        employees: {
            path: 'employees',
            add: 'Add employee profile',
            columns: [
                'code',
                'name',
                'branch_id',
                'department_id',
                'skills',
                'experience_years',
                'capacity',
                'present',
                'active_assignments',
                'is_active',
                'is_available'
            ],
            fields: [
                lookup('user_id', 'Staff login account', 'users'),
                lookup('department_id', 'Department', 'departments'),
                field('code', 'Employee code', 'text', required),
                field(
                    'skills',
                    'Service skills (select one or more)',
                    'multi',
                    {
                        options: services,
                        required: true
                    }
                ),
                field('experience_years', 'Experience years', 'number', {
                    min: 0,
                    max: 80,
                    step: 0.01,
                    required: true
                }),
                field(
                    'capacity',
                    'Concurrent assignment capacity',
                    'number',
                    {
                        min: 1,
                        max: 50,
                        default: 3,
                        required: true
                    }
                ),
                field('is_active', 'Active profile', 'checkbox', {
                    default: true
                }),
                field('is_available', 'Accept assignments', 'checkbox', {
                    default: true
                })
            ]
        },

        attendance: {
            path: 'attendance',
            add: 'Record attendance',
            columns: [
                'employee_name',
                'branch_id',
                'direction',
                'occurred_at',
                'source'
            ],
            fields: [
                lookup('employee_id', 'Employee', 'employees'),
                choice('direction', 'Event', ['in', 'out'])
            ]
        },

        biometric: {
            path: 'devices',
            add: 'Register device',
            columns: [
                'code',
                'name',
                'branch_id',
                'id',
                'is_active'
            ],
            fields: [
                lookup('branch_id', 'Branch', 'branches'),
                field('code', 'Device code', 'text', required),
                field('name', 'Device name', 'text', required)
            ]
        },

        reception: {
            path: 'visits',
            add: 'Check in customer',
            columns: [
                'customer_name',
                'branch_id',
                'service',
                'requirement',
                'contact',
                'employee_name',
                'status',
                'created_at'
            ],
            fields: [
                lookup('branch_id', 'Branch', 'branches'),
                field('customer_name', 'Customer name', 'text', required),
                field('contact', 'Contact (optional)'),
                choice('service', 'Requested service', services),
                field(
                    'requirement',
                    'Customer requirement',
                    'textarea',
                    required
                )
            ]
        },

        assignment: {
            path: 'assignment',
            columns: [
                'employee_name',
                'customer_name',
                'service',
                'customer_context',
                'score',
                'reason',
                'status',
                'created_at'
            ]
        },

        approvals: {
            path: 'approvals',
            columns: [
                'summary',
                'branch_id',
                'service',
                'interest_score',
                'status',
                'decision_note',
                'created_at'
            ]
        },

        appointments: {
            path: 'appointments',
            add: 'Schedule appointment',
            columns: [
                'customer_name',
                'employee_name',
                'branch_id',
                'starts_at',
                'ends_at',
                'status',
                'notes'
            ],
            fields: [
                lookup('branch_id', 'Branch', 'branches'),
                lookup('employee_id', 'Employee', 'employees'),
                field('customer_name', 'Customer name', 'text', required),
                field(
                    'starts_at',
                    'Start (local device time)',
                    'datetime-local',
                    required
                ),
                field(
                    'ends_at',
                    'End (local device time)',
                    'datetime-local',
                    required
                ),
                field('notes', 'Meeting notes', 'textarea')
            ]
        },

        notifications: {
            path: 'notifications',
            columns: [
                'message',
                'created_at',
                'read_at'
            ]
        }
    };

    const config = configs[module];

    let options = {};
    let records = [];
    let offset = 0;
    let hasMore = false;
    let version = 0;
    let busy = false;
    let editing = null;

    const base = () =>
        '/api/v1/business/organizations/' +
        encodeURIComponent($('businessOrg').value);

    const message = (id, text) => {
        const el = $(id);
        el.textContent = text;
        el.hidden = !text;
    };

    async function request(url, method = 'GET', data) {
        const init = {
            method,
            credentials: 'same-origin',
            cache: 'no-store'
        };

        if (data instanceof FormData) {
            init.body = data;
        } else if (data !== undefined) {
            init.headers = {
                'Content-Type': 'application/json'
            };

            init.body = JSON.stringify(data);
        }

        const res = await fetch(url, init);

        let body = {};

        try {
            body = await res.json();
        } catch {}

        if (res.status === 401) {
            location.replace('/login');
            throw Error('Session expired');
        }

        if (!res.ok) {
            throw Error(
                typeof body.detail === 'string'
                    ? body.detail
                    : res.status === 422
                        ? 'Check required fields and valid values.'
                        : 'Request failed (' + res.status + ')'
            );
        }

        return body;
    }

    function button(parent, text, handler, cls = 'table-action') {
        const b = mk('button', text, cls);

        b.type = 'button';
        b.addEventListener('click', handler);

        parent.append(b);

        return b;
    }

    function nameFrom(list, id) {
        return (options[list] || [])
            .find(o => o.id === id)?.name || id || '—';
    }

    function display(k, v) {
        if (v === null || v === undefined || v === '') {
            return '—';
        }

        if (typeof v === 'boolean') {
            return v ? 'Yes' : 'No';
        }

        if (k === 'branch_id') {
            return nameFrom('branches', v);
        }

        if (k === 'department_id') {
            return nameFrom('departments', v);
        }

        if (k === 'device_id') {
            return nameFrom('devices', v);
        }

        if (k === 'employee_id') {
            return nameFrom('employees', v);
        }

        if (k.endsWith('_at')) {
            const d = new Date(v);

            return Number.isNaN(d.getTime())
                ? String(v)
                : d.toLocaleString('en-IN', {
                    timeZone: 'Asia/Kolkata'
                });
        }

        if (Array.isArray(v)) {
            return v.map(label).join(', ');
        }

        if (
            ['service', 'availability', 'status', 'direction']
                .includes(k)
        ) {
            return label(v);
        }

        if (k === 'price_inr') {
            return Number(v).toLocaleString('en-IN', {
                style: 'currency',
                currency: 'INR'
            });
        }

        return String(v);
    }

    function action(
        text,
        path,
        data,
        confirmText = text + '?'
    ) {
        return async () => {
            if (busy || !window.confirm(confirmText)) {
                return;
            }

            busy = true;

            message('businessError', '');

            try {
                await request(base() + path, 'POST', data);

                message(
                    'businessNotice',
                    text + ' successful.'
                );

                await load();

            } catch (e) {
                message('businessError', e.message);
            } finally {
                busy = false;
            }
        };
    }

    function rowActions(row, cell) {
        if (
            ['inventory', 'employees'].includes(module)
            && admin
        ) {
            button(
                cell,
                'Edit',
                () => openForm(
                    config.fields,
                    config.path,
                    row
                )
            );
        }

        if (module === 'biometric' && row.is_active) {
            button(
                cell,
                'Disable',
                action(
                    'Disable device',
                    '/devices/' + row.id + '/disable',
                    undefined
                )
            );
        }

        if (
            module === 'reception'
            && row.status === 'waiting'
        ) {
            button(
                cell,
                'Retry assignment',
                action(
                    'Assignment',
                    '/assignment',
                    {
                        visit_id: row.id
                    }
                )
            );
        }

        if (
            module === 'reception'
            && row.status !== 'closed'
        ) {
            button(
                cell,
                'Check out',
                action(
                    'Check out',
                    '/visits/' + row.id + '/checkout'
                )
            );
        }

        if (
            module === 'approvals'
            && ['pending', 'more_information'].includes(row.status)
        ) {
            button(
                cell,
                'Review',
                () => openForm(
                    [
                        choice(
                            'status',
                            'Decision',
                            [
                                'approved',
                                'rejected',
                                'more_information'
                            ]
                        ),
                        field(
                            'note',
                            'Decision reason',
                            'textarea',
                            required
                        )
                    ],
                    'approvals/' + row.id + '/decision'
                )
            );
        }

        if (
            module === 'approvals'
            && row.status === 'approved'
        ) {
            button(
                cell,
                'Assign / retry',
                action(
                    'Assignment',
                    '/assignment',
                    {
                        approval_id: row.id
                    }
                )
            );
        }

        if (
            (module === 'assignment' && row.status === 'active')
            || (
                module === 'appointments'
                && row.status === 'scheduled'
            )
        ) {
            for (const status of ['completed', 'cancelled']) {
                button(
                    cell,
                    label(status),
                    action(
                        label(status),
                        '/' + config.path + '/' + row.id + '/status',
                        {
                            status
                        }
                    )
                );
            }
        }

        if (module === 'notifications' && !row.read_at) {
            button(
                cell,
                'Mark read',
                action(
                    'Mark read',
                    '/notifications/' + row.id + '/read',
                    undefined
                )
            );
        }

        if (!cell.children.length) {
            cell.textContent = '—';
        }
    }

    function render() {
        const head = $('businessHead');
        const body = $('businessRows');

        head.replaceChildren();
        body.replaceChildren();

        const tr = mk('tr');

        for (const k of config.columns) {
            tr.append(
                mk('th', label(k.replace('_id', '')))
            );
        }

        tr.append(mk('th', 'Actions'));

        head.append(tr);

        const q = $('businessSearch')
            .value
            .trim()
            .toLowerCase();

        const filter = $('businessStatus').value;

        const rows = records.filter(r =>
            (
                !filter
                || String(
                    r.status
                    ?? r.availability
                    ?? r.is_active
                    ?? ''
                ) === filter
            )
            && config.columns
                .map(k => display(k, r[k]))
                .join(' ')
                .toLowerCase()
                .includes(q)
        );

        for (const r of rows) {
            const row = mk('tr');

            for (const k of config.columns) {
                row.append(
                    mk('td', display(k, r[k]))
                );
            }

            const cell = mk('td');

            rowActions(r, cell);

            row.append(cell);

            body.append(row);
        }

        if (!rows.length) {
            const r = mk('tr');

            const c = mk(
                'td',
                'No matching records.',
                'empty-table'
            );

            c.colSpan = config.columns.length + 1;

            r.append(c);

            body.append(r);
        }

        $('businessCount').textContent =
            `${rows.length} displayed · records ` +
            `${records.length ? offset + 1 : 0}–` +
            `${offset + records.length}`;

        $('businessPrevious').disabled = offset === 0;
        $('businessNext').disabled = !hasMore;
    }

    function renderStatus() {
        const select = $('businessStatus');
        const old = select.value;

        select.replaceChildren(
            new Option('All statuses', '')
        );

        const values = new Set(
            records.map(r =>
                String(
                    r.status
                    ?? r.availability
                    ?? r.is_active
                    ?? ''
                )
            ).filter(Boolean)
        );

        for (const v of values) {
            select.add(
                new Option(
                    label(
                        v === 'true'
                            ? 'active'
                            : v === 'false'
                                ? 'inactive'
                                : v
                    ),
                    v
                )
            );
        }

        if (values.has(old)) {
            select.value = old;
        }
    }

    function metrics(data) {
        $('businessMetrics').replaceChildren();

        for (const [k, v] of Object.entries(data)) {
            const card = mk(
                'article',
                '',
                'stat-card'
            );

            card.append(
                mk('p', label(k)),
                mk('h3', v)
            );

            $('businessMetrics').append(card);
        }

        $('metricSection').hidden = false;
    }

    async function load() {
        const stamp = ++version;

        message('businessError', '');

        if (!$('businessOrg').value) {
            message(
                'businessError',
                'No active organization is available.'
            );

            return;
        }

        try {
            const root = base();

            if (module === 'analytics') {
                const data = await request(
                    root + '/analytics'
                );

                if (stamp === version) {
                    metrics(data);
                }

                return;
            }

            const [look, data] = await Promise.all([
                request(root + '/options'),
                request(
                    root + '/records/' + module +
                    '?limit=50&offset=' + offset
                )
            ]);

            if (stamp !== version) {
                return;
            }

            options = look;
            records = data.records;
            hasMore = data.has_more;

            renderStatus();
            render();

            if (module === 'biometric') {
                $('extraPanel').hidden = false;

                $('extraRows').replaceChildren();

                for (const r of data.identities || []) {
                    const tr = mk('tr');

                    for (
                        const k of [
                            'device_id',
                            'external_id',
                            'employee_id'
                        ]
                    ) {
                        tr.append(
                            mk('td', display(k, r[k]))
                        );
                    }

                    $('extraRows').append(tr);
                }
            }

        } catch (e) {
            if (stamp === version) {
                message('businessError', e.message);
            }
        }
    }

    function openForm(fields, path, row = null) {
        if (busy || !$('businessOrg').value) {
            return;
        }

        editing = {
            fields,
            path,
            row
        };

        $('businessDialogTitle').textContent =
            row ? 'Edit record' : 'New record';

        $('businessFields').replaceChildren();

        message('businessFormError', '');

        for (const f of fields) {
            const wrap = mk('div', '', 'field');

            const id = 'field_' + f.key;

            const lab = mk('label', f.title);

            lab.htmlFor = id;

            wrap.append(lab);

            let input;

            if (f.type === 'multi') {
                const group = mk(
                    'fieldset',
                    '',
                    'skill-options'
                );

                group.id = id;

                const legend = mk(
                    'legend',
                    'Select all applicable skills',
                    'skill-legend'
                );

                group.append(legend);

                lab.removeAttribute('for');

                lab.id = id + '_label';

                group.setAttribute(
                    'aria-labelledby',
                    lab.id
                );

                const list =
                    typeof f.options === 'string'
                        ? (options[f.options] || [])
                        : f.options.map(x => ({
                            id: x,
                            name: label(x)
                        }));

                for (const o of list) {
                    const item = mk(
                        'label',
                        '',
                        'skill-option'
                    );

                    const check = mk('input');

                    check.type = 'checkbox';

                    check.value = o.id;

                    check.checked = (
                        row?.[f.key] || f.default || []
                    ).includes(o.id);

                    item.append(
                        check,
                        mk('span', o.name)
                    );

                    group.append(item);
                }

                const boxes = Array.from(
                    group.querySelectorAll('input')
                );

                const hint = mk(
                    'p',
                    '',
                    'skill-count'
                );

                hint.setAttribute(
                    'aria-live',
                    'polite'
                );

                const validate = () => {
                    const count = boxes.filter(
                        b => b.checked
                    ).length;

                    hint.textContent =
                        count + ' skill' +
                        (count === 1 ? '' : 's') +
                        ' selected';

                    if (boxes.length) {
                        boxes[0].setCustomValidity(
                            f.required && !count
                                ? 'Select at least one service skill.'
                                : ''
                        );
                    }
                };

                group.addEventListener(
                    'change',
                    validate
                );

                validate();

                wrap.append(group, hint);

                $('businessFields').append(wrap);

                continue;

            } else if (f.type === 'select') {
                input = mk('select');

                input.multiple = f.type === 'multi';

                const list =
                    typeof f.options === 'string'
                        ? (options[f.options] || [])
                        : f.options.map(x => ({
                            id: x,
                            name: label(x)
                        }));

                if (!input.multiple) {
                    input.add(
                        new Option('Select...', '')
                    );
                }

                for (const o of list) {
                    input.add(
                        new Option(o.name, o.id)
                    );
                }

                if (input.multiple) {
                    for (const op of input.options) {
                        op.selected = (
                            row?.[f.key] || []
                        ).includes(op.value);
                    }
                } else {
                    input.value =
                        row?.[f.key]
                        ?? f.default
                        ?? (
                            typeof f.options === 'string'
                                ? ''
                                : list[0]?.id ?? ''
                        );
                }

                if (row && f.key === 'user_id') {
                    if (
                        !Array.from(input.options)
                            .some(x => x.value === row.user_id)
                    ) {
                        input.add(
                            new Option(row.name, row.user_id)
                        );
                    }

                    input.value = row.user_id;

                    input.disabled = true;
                }

            } else {
                input = mk(
                    f.type === 'textarea'
                        ? 'textarea'
                        : 'input'
                );

                if (f.type !== 'textarea') {
                    input.type = f.type;
                }

                if (f.type === 'checkbox') {
                    input.checked =
                        f.key === 'verified'
                            ? false
                            : (
                                row?.[f.key]
                                ?? f.default
                                ?? false
                            );
                } else {
                    input.value =
                        row?.[f.key]
                        ?? f.default
                        ?? '';
                }
            }

            input.id = id;
            input.required = !!f.required;

            if (f.min !== undefined) {
                input.min = f.min;
            }

            if (f.max !== undefined) {
                input.max = f.max;
            }

            if (f.step !== undefined) {
                input.step = f.step;
            }

            wrap.append(input);

            $('businessFields').append(wrap);
        }

        $('businessDialog').showModal();
    }

    $('businessForm').addEventListener(
        'submit',
        async e => {
            e.preventDefault();

            if (busy || !editing) {
                return;
            }

            const {fields, path, row} = editing;

            const payload = {};

            for (const f of fields) {
                const i = $('field_' + f.key);

                let value =
                    f.type === 'checkbox'
                        ? i.checked
                        : f.type === 'multi'
                            ? Array.from(
                                i.querySelectorAll(
                                    'input[type=checkbox]:checked'
                                ),
                                x => x.value
                            )
                            : i.value.trim();

                if (
                    f.type === 'multi'
                    && f.required
                    && !value.length
                ) {
                    message(
                        'businessFormError',
                        'Select at least one service skill.'
                    );

                    return;
                }

                if (f.type === 'datetime-local' && value) {
                    value = new Date(value).toISOString();
                }

                if (f.type === 'number' && value !== '') {
                    value = Number(value);
                }

                if (value === '' && !f.required) {
                    value = null;
                }

                if (
                    (value === null && f.key === 'description')
                    || (value === null && f.key === 'notes')
                ) {
                    value = '';
                }

                payload[f.key] = value;
            }

            busy = true;

            $('businessSave').disabled = true;

            try {
                const result = await request(
                    base() + '/' + path +
                    (row ? '/' + row.id : ''),
                    row ? 'PUT' : 'POST',
                    payload
                );

                $('businessDialog').close();

                message(
                    'businessNotice',
                    module === 'reception'
                        ? (
                            result.assignment_id
                                ? 'Customer checked in and assigned.'
                                : 'Customer checked in. No suitable employee yet.'
                        )
                        : 'Record saved.'
                );

                if (result.device_token) {
                    $('deviceSecret').value =
                        'Device ID: ' + result.id +
                        '\nToken: ' + result.device_token;

                    $('tokenDialog').showModal();
                }

                await load();

            } catch (err) {
                message(
                    'businessFormError',
                    err.message
                );
            } finally {
                busy = false;
                $('businessSave').disabled = false;
            }
        }
    );

    for (const id of ['businessClose', 'businessCancel']) {
        $(id).addEventListener(
            'click',
            () => {
                if (!busy) {
                    $('businessDialog').close();
                }
            }
        );
    }

    $('businessDialog').addEventListener(
        'cancel',
        e => {
            if (busy) {
                e.preventDefault();
            }
        }
    );

    $('tokenClose').addEventListener(
        'click',
        () => {
            $('tokenDialog').close();
        }
    );

    $('tokenDialog').addEventListener(
        'close',
        () => {
            $('deviceSecret').value = '';
        }
    );

    $('businessRefresh').addEventListener(
        'click',
        () => {
            if (!busy) {
                load();
            }
        }
    );

    $('businessSearch').addEventListener(
        'input',
        () => {
            if (config) {
                render();
            }
        }
    );

    $('businessStatus').addEventListener(
        'change',
        () => {
            if (config) {
                render();
            }
        }
    );

    $('businessOrg').addEventListener(
        'change',
        () => {
            offset = 0;
            records = [];
            options = {};

            if (config) {
                render();
            }

            load();
        }
    );

    $('businessPrevious').addEventListener(
        'click',
        () => {
            offset = Math.max(0, offset - 50);

            load();
        }
    );

    $('businessNext').addEventListener(
        'click',
        () => {
            if (hasMore) {
                offset += 50;

                load();
            }
        }
    );

    if (
        config?.add
        && (module !== 'appointments' || desk)
    ) {
        button(
            $('businessActions'),
            '+ ' + config.add,
            () => openForm(
                config.fields,
                config.path
            ),
            'action-button'
        );
    }

    if (module === 'biometric') {
        button(
            $('businessActions'),
            'Map identity',
            () => openForm(
                [
                    lookup(
                        'device_id',
                        'Device',
                        'devices'
                    ),
                    field(
                        'external_id',
                        'Device employee identifier',
                        'text',
                        required
                    ),
                    lookup(
                        'employee_id',
                        'Employee',
                        'employees'
                    )
                ],
                'identities'
            ),
            'action-button'
        );
    }

    if (module === 'inventory') {
        const input = mk('input');

        input.type = 'file';
        input.accept = '.csv,.xlsx';
        input.hidden = true;

        $('businessActions').append(input);

        button(
            $('businessActions'),
            'Import CSV / Excel',
            () => input.click(),
            'outline-button'
        );

        input.addEventListener(
            'change',
            async () => {
                if (!input.files.length || busy) {
                    return;
                }

                const data = new FormData();

                data.append(
                    'file',
                    input.files[0]
                );

                busy = true;

                try {
                    const result = await request(
                        base() + '/inventory/import',
                        'POST',
                        data
                    );

                    message(
                        'businessNotice',
                        result.imported +
                        ' inventory records imported; ' +
                        'verify each record before matching.'
                    );

                    await load();

                } catch (e) {
                    message(
                        'businessError',
                        e.message
                    );
                } finally {
                    busy = false;
                    input.value = '';
                }
            }
        );
    }

    if (module === 'analytics') {
        $('directoryPanel').hidden = true;

        const b = button(
            $('metricSection'),
            'Refresh analytics',
            () => load(),
            'outline-button'
        );

        b.style.marginTop = '14px';

        button(
            $('metricSection'),
            'Export metrics CSV',
            async () => {
                try {
                    const data = await request(
                        base() + '/analytics'
                    );

                    const blob = new Blob(
                        [
                            'Metric,Value\n' +
                            Object.entries(data)
                                .map(([k, v]) => k + ',' + v)
                                .join('\n')
                        ],
                        {
                            type: 'text/csv'
                        }
                    );

                    const url = URL.createObjectURL(blob);

                    const a = document.createElement('a');

                    a.href = url;
                    a.download = 'hollovest_metrics.csv';

                    a.click();

                    URL.revokeObjectURL(url);

                } catch (e) {
                    message(
                        'businessError',
                        e.message
                    );
                }
            },
            'outline-button'
        );
    }

    load();
    // Poll approval records while idle, retaining the selected filters and page.
    if (module === 'approvals') {
        setInterval(() => {
            if (!busy && !document.hidden && !document.querySelector('dialog[open]') && !document.activeElement?.matches('input,textarea,select')) load();
        }, 15000);
    }

})();