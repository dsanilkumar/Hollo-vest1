(() => {
    'use strict';
    const $ = id => document.getElementById(id);
    const org = $('integratedOrg');
    const screen = document.body.dataset.workspace;
    if (!org || !screen) return;
    const base = () => `/api/v1/integration/organizations/${encodeURIComponent(org.value)}`;
    const status = (message) => { $('integrationStatus').textContent = message; };
    let busy = false;
    const el = (tag, text = '', cls = '') => {const node = document.createElement(tag); node.textContent = text; if(cls) node.className = cls; return node;};
    const button = (text, cls='outline-button') => { const b=el('button',text,cls); b.type='button'; return b; };
    const pretty = v => String(v || 'Not specified').replaceAll('_',' ');
    const date = v => v ? new Date(v).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})+' IST' : '—';
    const money = v => v == null ? '—' : '₹'+Number(v).toLocaleString('en-IN');
    const formData = form => Object.fromEntries(new FormData(form));
    async function api(path, method='GET', data=null) {
        const headers = {Accept:'application/json'};
        let body;
        if(data instanceof FormData) body=data;
        else if(data!==null) {headers['Content-Type']='application/json';body=JSON.stringify(data);}
        const res=await fetch(base()+path,{method,credentials:'same-origin',cache:'no-store',headers,body});
        if(res.status===401){location.assign('/login');throw new Error('Sign in required');}
        const result=await res.json().catch(()=>({}));
        if(!res.ok) throw new Error(typeof result.detail==='string'?result.detail:'Invalid or missing input. Verify the entered details.');
        return result;
    }
    async function run(task) {
        if(busy)return;
        busy=true;
        try{await task();}catch(e){status(e.message || 'Request failed');}finally{busy=false;}
    }
    function on(id,event,fn){const x=$(id);if(x)x.addEventListener(event,fn);}
    function field(parent,label,control){const l=el('label',label);l.append(control);parent.append(l);return control;}
    function select(parent,label,items){const s=el('select'); for(const [value,text] of items)s.add(new Option(text,value));return field(parent,label,s);}
    function textArea(parent,label,value='',max=1000){const x=el('textarea');x.value=value;x.maxLength=max;x.rows=3;return field(parent,label,x);}
    function detail(label){const d=el('details');d.append(el('summary',label));return d;}
    function heading(card,title,subtitle,pill,good=false){const row=el('div','','row-head'), info=el('div');info.append(el('h4',title),el('p',subtitle,'subtle'));row.append(info);if(pill)row.append(el('span',pill,'intake-pill'+(good?' good':'')));card.append(row);}
    function empty(root,message){root.append(el('p',message,'intake-empty'));}
    function pagination(root,offset,total,reload){root.replaceChildren();const p=button('Previous'),n=button('Next');p.disabled=offset<=0;n.disabled=offset+50>=total;p.addEventListener('click',()=>run(()=>reload(Math.max(0,offset-50))));n.addEventListener('click',()=>run(()=>reload(offset+50)));root.append(p,el('span',total?`${offset+1}–${Math.min(offset+50,total)} of ${total}`:'0 records'),n);}
    const addOptions = (control,records,label) => {const selected=control.value;control.replaceChildren(new Option('Choose…',''));for(const item of records)control.add(new Option(label(item),item.id));if(records.some(x=>x.id===selected))control.value=selected;else if(records.length===1)control.value=records[0].id;};
    async function searchContacts(query='',control=$('requestContact')){if(!control)return;const {records}=await api('/customers?limit=100&q='+encodeURIComponent(query));addOptions(control,records.filter(r=>r.is_active),r=>r.full_name+' · '+r.phone);}
    async function searchRequests(query='',control){if(!control)return;const {records}=await api('/requests?limit=100&q='+encodeURIComponent(query));addOptions(control,records.filter(r=>!['closed','converted'].includes(r.status)),r=>r.customer_name+' · '+r.reference+' · '+pretty(r.service_type));}
    let contactOffset=0, requestOffset=0, followOffset=0;
    async function loadContacts(offset=0){
        contactOffset=offset;const q=$('contactSearch').elements.q.value;
        const {records,total}=await api('/customers?offset='+offset+'&q='+encodeURIComponent(q));
        $('contactCount').textContent=total+' records';const root=$('contactList');root.replaceChildren();
        if(!records.length)empty(root,'No customers found. Import a company CSV or add a customer above.');
        for(const r of records){
            const card=el('article','','intake-card');heading(card,r.full_name,`${r.phone} · ${r.email||'No email'} · ${pretty(r.source)}`,r.is_active?'Active':'Inactive',r.is_active);
            const permissions=el('p',Object.entries(r.permissions).map(([key,value])=>`${pretty(key)}: ${value?'permitted':'not permitted'}`).join('  ·  '));card.append(permissions);
            const d=detail('Record communication permission');const f=el('div','','intake-form');const channel=select(f,'Channel',[['whatsapp','WhatsApp'],['email','Email'],['phone','Phone']]);const grant=select(f,'Permission',[['','Choose status'],['yes','Grant — verified permission'],['no','Revoke permission']]);const evidence=textArea(f,'Evidence / source of permission');evidence.placeholder='e.g. confirmed during a phone conversation on …';const save=button('Save permission','action-button');f.append(save);d.append(f);card.append(d);
            save.addEventListener('click',()=>run(async()=>{if(!grant.value||evidence.value.trim().length<8)throw new Error('Choose permission and record actual evidence.');if(!window.confirm('Record this customer communication preference?'))return;await api('/customers/'+r.id+'/permission','POST',{channel:channel.value,granted:grant.value==='yes',evidence:evidence.value.trim()});await loadContacts(contactOffset);status('Communication permission recorded.');}));
            const actions=el('div','','intake-actions');const link=el('a','Record a client request','outline-button');link.href='/dashboard/customer-requests?customer='+encodeURIComponent(r.id);actions.append(link);card.append(actions);root.append(card);
        }
        pagination($('contactPages'),offset,total,loadContacts);
    }
    async function loadRequestRegister(offset=0){
        if(!$('requestList'))return;
        requestOffset=offset;const q=$('requestSearch').elements.q.value;
        const {records,total}=await api('/requests?offset='+offset+'&q='+encodeURIComponent(q));$('requestCount').textContent=total+' records';const root=$('requestList');root.replaceChildren();if(!records.length)empty(root,'No client requests recorded yet.');
        for(const r of records){
            const card=el('article','','intake-card');heading(card,r.customer_name,`${r.reference} · ${pretty(r.service_type)} · ${date(r.created_at)}`,pretty(r.status),r.analysis_completed);
            card.append(el('p',r.requirement_text));card.append(el('p',`${r.city||'City not yet analyzed'} · Budget: ${money(r.budget_max)} · Area: ${r.area_sqft??'—'} sq ft`,'subtle'));
            const d=detail('View AI analysis and verified inventory matches');const panel=el('div');d.append(panel);card.append(d);
            d.addEventListener('toggle',()=>{if(d.open&&!d.dataset.loaded)run(async()=>{panel.replaceChildren(el('p','Loading…'));const data=await api('/requests/'+r.id);panel.replaceChildren();d.dataset.loaded='1';if(!data.analysis){panel.append(el('p','Analysis is pending or unavailable. Refresh after the automation worker processes this request.'));}
                else{const req=data.analysis.requirements||{};const info=Object.entries(req).filter(([,v])=>v!==null&&v!==undefined&&v!==''&&(!Array.isArray(v)||v.length)).map(([k,v])=>`${pretty(k)}: ${Array.isArray(v)?v.join(', '):typeof v==='object'?JSON.stringify(v):v}`).join('\n');panel.append(el('pre',info||'No extracted information'));}
                if(data.matches){panel.append(el('h4','Inventory matching'),el('p',data.matches.message||pretty(data.matches.status)));for(const m of data.matches.matches||[]){const p=m.property;panel.append(el('p',`${p.title} · ${p.city}, ${p.location} · ${money(p.price)} · ${m.score}% match`));}}
                if(data.recommendations?.items?.length){panel.append(el('h4','Latest recommendation'),el('pre',data.recommendations.items[0].message));}
            });});
            const actions=el('div','','intake-actions');const link=el('a','Prepare AI follow-up','outline-button');link.href='/dashboard/ai-follow-up?enquiry='+encodeURIComponent(r.id);actions.append(link);const ap=button('Use for appointment');ap.addEventListener('click',()=>{const s=$('appointmentEnquiry');if(![...s.options].some(x=>x.value===r.id))s.add(new Option(r.customer_name+' · '+r.reference,r.id));s.value=r.id;$('appointmentForm').scrollIntoView({behavior:'smooth',block:'center'});});actions.append(ap);card.append(actions);root.append(card);
        }
        pagination($('requestPages'),offset,total,loadRequestRegister);
    }
    async function loadFollowups(offset=0){
        followOffset=offset;const {records,total,email_enabled}=await api('/ai-follow-up?offset='+offset);$('followupCount').textContent=total+' records';const root=$('followupList');root.replaceChildren();if(!records.length)empty(root,'No drafts yet. Select a customer request to generate one.');
        for(const r of records){
            const card=el('article','','intake-card');const label=r.status==='pending'?'Awaiting approval':r.provider==='staff_manual'&&r.status==='unknown'?'Manual handoff · unverified':r.status==='simulated'?'Simulation only':r.status==='submitted'?'Provider accepted':pretty(r.status);
            heading(card,r.customer_name||'Customer',`${pretty(r.channel)} · ${r.recipient} · ${date(r.created_at)}`,label,r.status==='submitted');
            if(r.status==='pending'){
                const box=el('div','','intake-form');box.append(el('p',r.provider==='staff_draft_groq'?'Groq-generated draft. Review factual accuracy.':'Local template draft. Review before sending.','subtle'));
                const msg=textArea(box,'Review and edit message',r.content,2000);msg.rows=5;
                const modes=[['manual','Manual handoff — open messaging app'],['simulation','Simulation — no real send']];if(r.channel==='email'&&email_enabled)modes.push(['email_api','Send email through configured API']);
                const mode=select(box,'Delivery method',modes);const actions=el('div','','intake-actions');const approve=button('Confirm and continue','action-button'),cancel=button('Cancel draft');actions.append(approve,cancel);box.append(actions);card.append(box);
                approve.addEventListener('click',()=>run(async()=>{if(msg.value.trim().length<10)throw new Error('Enter a message of at least 10 characters.');const picked=mode.value;if(!window.confirm(picked==='email_api'?`Send the reviewed email to ${r.recipient}?`:picked==='manual'?`Approve a manual handoff to ${r.recipient}? You must complete the send in the external app.`:'Confirm simulation? Nothing will be sent.'))return;
                    const result=await api('/ai-follow-up/'+r.id+'/approve','POST',{content:msg.value.trim(),mode:picked,confirmed:true});await loadFollowups(followOffset);
                    if(result.manual_url){const handoff=el('div','','intake-panel');handoff.append(el('h3','Approved manual handoff'),el('p','Complete the message or call in your app. Hollovest has not verified delivery.'));const link=el('a','Open approved '+pretty(r.channel),'action-button');link.href=result.manual_url;if(r.channel==='whatsapp'){link.target='_blank';link.rel='noopener noreferrer';}handoff.append(link);root.prepend(handoff);handoff.scrollIntoView({behavior:'smooth',block:'center'});}
                    status(result.status==='simulated'?'Simulation recorded. No customer contacted.':result.status==='submitted'?'Email accepted by provider; delivery is not verified.':result.manual_url?'Manual handoff approved. Open the link to complete it.':'Provider acceptance not confirmed. Check provider dashboard.');}));
                cancel.addEventListener('click',()=>run(async()=>{if(!window.confirm('Cancel this draft?'))return;await api('/ai-follow-up/'+r.id+'/cancel','POST',{});await loadFollowups(followOffset);status('Draft cancelled.');}));
            }else{
                card.append(el('pre',r.content));if(r.last_error)card.append(el('p',r.last_error));
                if(r.reply)card.append(el('p','Recorded response: '+pretty(r.reply.outcome)+' · '+date(r.reply.received_at)),el('pre',r.reply.note));
                if(!r.reply&&['staff_manual','resend'].includes(r.provider)&&['submitted','sent','delivered','read','unknown'].includes(r.status)){
                    const d=detail('Record actual customer response');const form=el('div','','intake-form');const outcome=select(form,'Customer response',[['','Select response'],['interested','Interested'],['contact_request','Requested human contact'],['not_interested','Not interested'],['opt_out','Stop future messages'],['no_response','No response yet']]);const note=textArea(form,'Evidence / actual conversation notes');const save=button('Record response','action-button');form.append(save);d.append(form);card.append(d);save.addEventListener('click',()=>run(async()=>{if(!outcome.value||note.value.trim().length<5)throw new Error('Choose an actual outcome and record a note.');if(!window.confirm('Confirm this is a genuine recorded outcome, not a simulation?'))return;const result=await api('/ai-follow-up/'+r.id+'/record-reply','POST',{outcome:outcome.value,note:note.value.trim()});await loadFollowups(followOffset);status(result.message);}));
                }
            }
            root.append(card);
        }
        pagination($('followupPages'),offset,total,loadFollowups);
    }
    async function init(){
        if(screen==='customers'){$('csvTemplate').href=base()+'/customers/template.csv';await loadContacts();}
        if(screen==='requests'&&$('requestForm')){
            await searchContacts();await searchRequests('',$('appointmentEnquiry'));await loadRequestRegister();
            const chosen=new URLSearchParams(location.search).get('customer');if(chosen){const control=$('requestContact');if([...control.options].some(x=>x.value===chosen))control.value=chosen;else status('Search for the selected customer by name or phone.');}
        }
        if(screen==='followups'){await searchRequests('',$('draftEnquiry'));await loadFollowups();const chosen=new URLSearchParams(location.search).get('enquiry');if(chosen){const control=$('draftEnquiry');if([...control.options].some(x=>x.value===chosen))control.value=chosen;else{try{const data=await api('/requests/'+encodeURIComponent(chosen));if(!['closed','converted'].includes(data.record.status)){control.add(new Option(data.record.customer_name+' · '+data.record.reference,chosen));control.value=chosen;}}catch(e){status(e.message);}}}}
    }
    on('csvForm','submit',e=>{e.preventDefault();run(async()=>{const result=await api('/customers/import','POST',new FormData(e.target));e.target.reset();await loadContacts();status(`Import complete: ${result.customers_added} new contacts, ${result.existing_customers} existing, ${result.requests_added} new requests, ${result.duplicate_requests} duplicate requests.`);});});
    on('contactForm','submit',e=>{e.preventDefault();run(async()=>{const d=formData(e.target);d.email=d.email||null;const result=await api('/customers','POST',d);e.target.reset();await loadContacts();status(result.created?'Customer saved.':'Existing phone found; contact details were preserved.');});});
    on('contactSearch','submit',e=>{e.preventDefault();run(()=>loadContacts());});
    on('requestSearch','submit',e=>{e.preventDefault();run(()=>loadRequestRegister());});
    on('findRequestContact','click',()=>run(()=>searchContacts($('requestContactQuery').value)));
    on('findAppointmentRequest','click',()=>run(()=>searchRequests($('appointmentQuery').value,$('appointmentEnquiry'))));
    on('findDraftRequest','click',()=>run(()=>searchRequests($('draftQuery').value,$('draftEnquiry'))));
    on('requestForm','submit',e=>{e.preventDefault();run(async()=>{const result=await api('/requests','POST',formData(e.target));e.target.elements.requirement_text.value='';await loadRequestRegister();await searchRequests('',$('appointmentEnquiry'));status(result.created?'Client request saved. AI analysis queued.':'Identical active request already exists.');});});
    on('appointmentForm','submit',e=>{e.preventDefault();run(async()=>{const data=formData(e.target);data.preferred_at=new Date(data.preferred_at).toISOString();await api('/appointment-requests','POST',data);e.target.reset();$('refreshRequests')?.click();status('Appointment request saved. Review it in Appointment requests.');});});
    on('draftForm','submit',e=>{e.preventDefault();run(async()=>{status('Generating draft…');await api('/ai-follow-up/draft','POST',formData(e.target));await loadFollowups();status('Draft ready for review. No message has been sent.');});});
    on('refreshFollowups','click',()=>run(()=>loadFollowups()));
    org.addEventListener('change',()=>run(init));
    run(init);
})();
