"use strict";
function jElement(tag, text = "", className = "") {
    const node = document.createElement(tag);
    if (text)
        node.textContent = text;
    if (className)
        node.className = className;
    return node;
}
function jButton(text, callback) {
    const node = jElement("button", text, "button button-outline button-small");
    node.type = "button";
    node.addEventListener("click", callback);
    return node;
}
function jDate(value) {
    return value ? new Date(value).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short"
    }) + " IST" : "—";
}
function jLabel(value) {
    return String(value || "not available").replaceAll("_", " ");
}
let activeJourneyRecognition = null;
function jSpeak(text, lang = "en-IN") {
    if (!("speechSynthesis" in window))
        return;
    if (activeJourneyRecognition)
        activeJourneyRecognition.abort();
    speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = lang;
    utterance.rate = 0.95;
    speechSynthesis.speak(utterance);
}
function createJourneySection(enquiry) {
    const section = jElement("section", "", "journey-section");
    const base = `${ENQUIRY_API}/${enquiry.id}`;
    const title = jElement("h4", "Your service journey");
    const status = jElement("p", "", "form-status");
    status.setAttribute("role", "status");
    const panel = jElement("div", "", "journey-panel");
    panel.hidden = true;
    let voice = null;
    let startId = null;
    let appointmentId = null;
    let appointmentFingerprint = null;
    let turnId = null;
    let turnText = null;
    let pending = false;
    let recognition = null;
    let voiceLanguage = "en-IN";
    const error = e => {
        status.textContent = e.message || "Something went wrong.";
        status.className = "form-status error";
        if (e.status === 401)
            window.location.replace("/website/login");
    };
    async function action(fn) {
        if (pending)
            return;
        pending = true;
        status.textContent = "Working…";
        status.className = "form-status";
        const controls = Array.from(section.querySelectorAll("button, input, textarea, select"));
        const previous = controls.map(control => control.disabled);
        controls.forEach(control => {
            control.disabled = true;
        });
        try {
            await fn();
            status.textContent = "Updated.";
        }
        catch (e) {
            error(e);
        }
        finally {
            controls.forEach((control, i) => {
                control.disabled = previous[i];
            });
            pending = false;
        }
    }
    const refresh = jButton("Refresh journey", () => action(load));
    section.append(title, jElement("p", "Follow-up schedule, voice simulation, review status and appointment requests.", "small-note"), refresh, status, panel);
    async function load() {
        const data = await apiRequest(`${base}/journey`);
        if (voice) {
            const fresh = data.voice_sessions.find(v => v.id === voice.id);
            if (fresh && fresh.status !== voice.status)
                voice = await apiRequest(`${base}/voice/sessions/${voice.id}`);
        }
        render(data);
    }
    function render(data) {
        panel.hidden = false;
        panel.replaceChildren();
        const follow = jElement("div", "", "journey-block");
        follow.append(jElement("h4", "01 / Three-day follow-up"));
        if (data.follow_up) {
            const plan = data.follow_up;
            follow.append(jElement("p", `Status: ${jLabel(plan.status)} · Channels: ${plan.channels.join(", ") || "none"}`, "journey-status"));
            if (plan.reason)
                follow.append(jElement("p", jLabel(plan.reason), "small-note"));
            plan.steps.forEach(step => {
                const row = jElement("div", "", "journey-day");
                row.append(jElement("strong", `Day ${step.day}`), jElement("span", jDate(step.scheduled_at)), jElement("span", jLabel(step.status), "journey-pill"));
                if (step.dispatches.length)
                    row.append(jElement("small", step.dispatches.map(d => `${jLabel(d.channel)}: ${jLabel(d.status)}`).join(" · ")));
                follow.append(row);
            });
            if (["active", "waiting", "escalated"].includes(plan.status))
                follow.append(jButton("Stop this follow-up", () => action(async () => {
                    await apiRequest(`${base}/follow-up/stop`, "POST");
                    await load();
                })));
        }
        else {
            follow.append(jElement("p", "No follow-up scheduled. New analyzed enquiries with eligible consent are enrolled automatically."));
            if (data.follow_up_enabled)
                follow.append(jButton("Start follow-up for this enquiry", () => action(async () => {
                    await apiRequest(`${base}/follow-up/start`, "POST");
                    await load();
                })));
        }
        follow.append(jElement("p", "Development schedule: 10 AM IST for three days, starting tomorrow. No real messages or calls are sent.", "small-note"));
        panel.append(collapsibleJourney("Follow-up schedule", follow));
        const lead = jElement("div", "", "journey-block");
        lead.append(jElement("h4", "02 / Team leader review"));
        if (data.lead_review) {
            lead.append(jElement("p", `${jLabel(data.lead_review.status)} · ${jLabel(data.lead_review.signal)}`, "journey-status"));
            lead.append(jElement("p", "Simulated interest is recorded for operations staff review. Live calls are disabled.", "small-note"));
        }
        else
            lead.append(jElement("p", "No review requested. An explicit interested or contact-request response can open a review."));
        if (data.operations) {
            const op = data.operations;
            if (op.lead)
                lead.append(jElement("p", `Operations approval: ${jLabel(op.lead.status)}`, "journey-status"));
            if (op.lead?.status === "approved" && !op.assignments.length)
                lead.append(jElement("p", "Approved; specialist assignment pending. Staff can retry when a skilled employee is present and available with capacity.", "small-note"));
            else if (data.lead_review && data.lead_review.status === "pending")
                lead.append(jElement("p", "Awaiting operations handoff and branch routing.", "small-note"));
            for (const a of op.assignments)
                lead.append(jElement("p", `Assigned specialist: ${a.employee_name} · ${jLabel(a.status)}`, "small-note"));
            for (const v of op.visits)
                lead.append(jElement("p", `Branch visit: ${jLabel(v.status)}${v.employee_name ? " · " + v.employee_name : ""}`, "small-note"));
        }
        panel.append(lead);
        const voiceBlock = jElement("div", "", "journey-block");
        voiceBlock.append(jElement("h4", "03 / Voice conversation lab"), jElement("p", "Local simulation only. Text works without a microphone. Speech playback uses your browser. Optional browser speech recognition may use your browser vendor’s online service; only use it with permission. No phone call is placed.", "small-note"));
        if (data.voice_ai_provider === "groq")
            voiceBlock.append(jElement("p", "Optional Groq contextual response selection is enabled. Non-terminal text replies may be sent to Groq. Avoid sharing confidential information.", "small-note"));
        if (data.voice_enabled) {
            voiceBlock.append(jButton("Start / resume voice simulation", () => action(async () => {
                startId = startId || crypto.randomUUID();
                voice = await apiRequest(`${base}/voice/sessions`, "POST", { request_id: startId });
                startId = null;
                turnId = null;
                turnText = null;
                await load();
            })));
        }
        if (data.voice_sessions.length) {
            const sessions = jElement("select");
            sessions.setAttribute("aria-label", "Saved voice sessions");
            data.voice_sessions.forEach(v => {
                const option = jElement("option", `${jDate(v.created_at)} · ${jLabel(v.status)}${v.dispatch_id ? " · scheduled" : ""}`);
                option.value = v.id;
                sessions.append(option);
            });
            if (voice && data.voice_sessions.some(v => v.id === voice.id))
                sessions.value = voice.id;
            voiceBlock.append(sessions, jButton("Open saved session", () => action(async () => {
                voice = await apiRequest(`${base}/voice/sessions/${sessions.value}`);
                turnId = null;
                turnText = null;
                await load();
            })));
        }
        if (voice) {
            const transcript = jElement("div", "", "journey-transcript");
            const line = (who, text) => {
                const item = jElement("div", "", "journey-dialogue");
                item.append(jElement("strong", who), jElement("p", text));
                transcript.append(item);
            };
            line("Hollovest assistant", voice.opening);
            voice.turns.forEach(t => {
                line("You", t.customer_text);
                line(t.reply_provider === "groq" ? "Hollovest assistant · Groq selected" : "Hollovest assistant", t.assistant_text);
            });
            voiceBlock.append(transcript, jElement("p", `Session: ${jLabel(voice.status)}${voice.outcome ? " · " + jLabel(voice.outcome) : ""}`, "journey-status"));
            const audioActions = jElement("div", "", "communication-actions");
            const lang = jElement("select");
            lang.setAttribute("aria-label", "Speech language");
            for (const [value, label] of [["en-IN", "English"], ["hi-IN", "Hindi"], ["te-IN", "Telugu"]]) {
                const o = jElement("option", label);
                o.value = value;
                lang.append(o);
            }
            lang.value = voiceLanguage;
            lang.addEventListener("change", () => {
                voiceLanguage = lang.value;
            });
            audioActions.append(lang);
            if ("speechSynthesis" in window)
                audioActions.append(jButton("Speak latest response", () => jSpeak(voice.turns.at(-1)?.assistant_text || voice.opening, voiceLanguage)), jButton("Stop audio", () => speechSynthesis.cancel()));
            voiceBlock.append(audioActions);
            if (voice.status === "active" && data.voice_enabled) {
                const text = jElement("textarea", "", "incoming-message-input");
                text.placeholder = "Type your reply, e.g. Please call me";
                text.maxLength = 2000;
                text.rows = 3;
                text.setAttribute("aria-label", "Voice conversation reply");
                const actions = jElement("div", "", "communication-actions");
                const submit = jButton("Send reply", () => action(async () => {
                    const content = text.value.trim();
                    if (!content)
                        throw new Error("Enter a response.");
                    if (turnText !== content || !turnId) {
                        turnId = crypto.randomUUID();
                        turnText = content;
                    }
                    voice = await apiRequest(`${base}/voice/sessions/${voice.id}/turns`, "POST", { request_id: turnId, content });
                    turnId = null;
                    turnText = null;
                    if (voice.outcome === "opt_out")
                        await loadCommunicationPreferences();
                    await load();
                }));
                const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
                if (SpeechRecognition)
                    actions.append(jButton("Dictate reply (optional)", () => {
                        if (!window.confirm("Your browser may send microphone audio to its speech recognition provider. Continue?"))
                            return;
                        if (activeJourneyRecognition)
                            activeJourneyRecognition.abort();
                        if ("speechSynthesis" in window)
                            speechSynthesis.cancel();
                        recognition = new SpeechRecognition();
                        activeJourneyRecognition = recognition;
                        recognition.lang = voiceLanguage;
                        recognition.interimResults = false;
                        recognition.maxAlternatives = 1;
                        recognition.onresult = e => {
                            if (text.isConnected)
                                text.value = e.results[0][0].transcript;
                        };
                        recognition.onend = () => {
                            if (activeJourneyRecognition === recognition)
                                activeJourneyRecognition = null;
                        };
                        recognition.onerror = e => {
                            status.textContent = `Microphone unavailable: ${e.error}. You can type instead.`;
                        };
                        try {
                            recognition.start();
                        }
                        catch (e) {
                            error(e);
                        }
                    }));
                actions.append(submit, jButton("End simulation", () => action(async () => {
                    voice = await apiRequest(`${base}/voice/sessions/${voice.id}/end`, "POST");
                    await load();
                })));
                voiceBlock.append(text, actions);
            }
        }
        panel.append(collapsibleJourney("Voice lab · simulation", voiceBlock));
        const appointment = jElement("div", "", "journey-block");
        appointment.append(jElement("h4", "04 / Consultation and appointment request"), jElement("p", "Request a preferred date and time. Operations staff will review it and confirm an actual employee slot; submitting a request alone does not reserve availability.", "small-note"));
        const form = jElement("div", "", "journey-form");
        const mode = jElement("select");
        mode.setAttribute("aria-label", "Appointment mode");
        [["branch_visit", "Branch visit"], ["phone", "Phone consultation"], ["video", "Video consultation"]].forEach(([v, t]) => {
            const opt = jElement("option", t);
            opt.value = v;
            mode.append(opt);
        });
        const date = jElement("input");
        date.type = "datetime-local";
        date.step = 60;
        date.setAttribute("aria-label", "Preferred date and time IST");
        const location = jElement("input");
        location.placeholder = "Preferred city or branch";
        location.maxLength = 200;
        location.setAttribute("aria-label", "Preferred city or branch");
        const note = jElement("textarea");
        note.placeholder = "Optional note";
        note.maxLength = 1000;
        note.rows = 2;
        note.setAttribute("aria-label", "Appointment note");
        form.append(jElement("label", "Meeting type"), mode, jElement("label", "Preferred date and time (India time)"), date, location, note);
        form.append(jButton("Submit appointment request", () => action(async () => {
            if (!date.value)
                throw new Error("Choose a date and time.");
            const payload = {
                mode: mode.value, preferred_at: date.value + ":00+05:30", location: location.value.trim(), note: note.value.trim()
            };
            const fingerprint = JSON.stringify(payload);
            if (appointmentFingerprint !== fingerprint || !appointmentId) {
                appointmentId = crypto.randomUUID();
                appointmentFingerprint = fingerprint;
            }
            await apiRequest(`${base}/appointments`, "POST", { ...payload, request_id: appointmentId });
            appointmentId = null;
            appointmentFingerprint = null;
            await load();
        })));
        appointment.append(form);
        data.appointments.forEach(a => {
            const row = jElement("div", "", "journey-day");
            row.append(jElement("strong", jLabel(a.mode)), jElement("span", jDate(a.preferred_at)), jElement("span", jLabel(a.status), "journey-pill"));
            if (a.location)
                row.append(jElement("small", a.location));
            if (a.decision_note)
                row.append(jElement("small", a.decision_note));
            const linked = data.operations?.appointments?.find(item => item.customer_request_id === a.id);
            if (linked)
                row.append(jElement("p", `Operations appointment: ${jLabel(linked.status)} · ${new Date(linked.starts_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })} IST`, "small-note"));
            if (["requested", "confirmed"].includes(a.status))
                row.append(jButton("Cancel request", () => action(async () => {
                    await apiRequest(`${base}/appointments/${a.id}/cancel`, "POST");
                    await load();
                })));
            appointment.append(row);
        });
        panel.append(appointment);
    }
    section.addEventListener("workspace:open", () => {
        if (!panel.querySelector("textarea:not(:placeholder-shown)") && !voice)
            action(load);
    });
    setTimeout(() => {
        if (section.isConnected)
            action(load);
    }, 120);
    return section;
}
async function initializeStaffWorkspace() {
    const content = getElement("staffContent");
    if (!content)
        return;
    const status = getElement("staffStatus");
    const refresh = getElement("staffRefresh");
    let busy = false;
    async function load() {
        if (busy)
            return;
        busy = true;
        refresh.disabled = true;
        try {
            const account = await apiRequest(`${AUTH_API}/me`);
            if (!["manager", "admin"].includes(account.role)) {
                content.hidden = true;
                status.textContent = "Staff access required.";
                return;
            }
            const queue = await apiRequest("/api/v1/staff/review-queue");
            content.hidden = false;
            status.textContent = "Review queue updated.";
            getElement("staffLeadCount").textContent = queue.leads.filter(r => r.status === "pending").length;
            getElement("staffAppointmentCount").textContent = queue.appointments.filter(r => r.status === "requested").length;
            const render = (id, rows, isLead) => {
                const target = getElement(id);
                target.replaceChildren();
                if (!rows.length)
                    target.append(jElement("p", "No records yet."));
                rows.forEach(r => {
                    const card = jElement("article", "", "staff-review-card");
                    card.append(jElement("strong", r.customer_name), jElement("p", r.requirement), jElement("p", `${jLabel(r.status)} · ${isLead ? jLabel(r.signal) : jLabel(r.mode) + " · " + jDate(r.preferred_at)}`, "journey-status"));
                    if (isLead && r.is_simulated)
                        card.append(jElement("p", "Simulation: do not contact real customers based on this signal.", "small-note"));
                    if (!isLead)
                        card.append(jElement("p", `${r.location || "No preferred location"}${r.note ? " · " + r.note : ""}`, "small-note"));
                    card.append(jElement("p", `Current follow-up permissions: ${Object.entries(r.preferences).filter(([, v]) => v).map(([k]) => k).join(", ") || "none"}`, "small-note"));
                    if (r.decision_note)
                        card.append(jElement("p", r.decision_note, "small-note"));
                    if (r.status === (isLead ? "pending" : "requested")) {
                        const note = jElement("textarea", "", "incoming-message-input");
                        note.rows = 2;
                        note.maxLength = 1000;
                        note.placeholder = "Decision note";
                        note.setAttribute("aria-label", "Decision note");
                        const actions = jElement("div", "", "communication-actions");
                        const decide = async (decision) => {
                            if (busy)
                                return;
                            busy = true;
                            const buttons = actions.querySelectorAll("button");
                            buttons.forEach(b => b.disabled = true);
                            try {
                                await apiRequest(`/api/v1/staff/${isLead ? "leads" : "appointments"}/${r.id}/decision`, "POST", { decision, note: note.value.trim() });
                                busy = false;
                                await load();
                            }
                            catch (e) {
                                status.textContent = e.message;
                                if (e.status === 401)
                                    window.location.replace("/website/login");
                            }
                            finally {
                                busy = false;
                                buttons.forEach(b => b.disabled = false);
                            }
                        };
                        actions.append(jButton(isLead ? "Approve review" : "Confirm request", () => decide(isLead ? "approved" : "confirmed")), jButton(isLead ? "Reject review" : "Decline request", () => decide(isLead ? "rejected" : "declined")));
                        card.append(note, actions);
                    }
                    target.append(card);
                });
            };
            render("staffLeads", queue.leads, true);
            render("staffAppointments", queue.appointments, false);
        }
        catch (e) {
            status.textContent = e.message;
            content.hidden = true;
            if (e.status === 401)
                window.location.replace("/website/login");
        }
        finally {
            busy = false;
            refresh.disabled = false;
        }
    }
    refresh.onclick = load;
    getElement("staffLogout").onclick = async () => {
        try {
            await apiRequest(`${AUTH_API}/logout`, "POST");
            window.location.replace("/website/login");
        }
        catch (e) {
            status.textContent = e.message;
        }
    };
    await load();
}
document.addEventListener("DOMContentLoaded", initializeStaffWorkspace);
window.addEventListener("pagehide", () => {
    const staff = getElement("staffContent");
    if (staff)
        staff.hidden = true;
    if (activeJourneyRecognition)
        activeJourneyRecognition.abort();
    if ("speechSynthesis" in window)
        speechSynthesis.cancel();
});
window.addEventListener("pageshow", e => {
    if (e.persisted)
        initializeStaffWorkspace();
});
function collapsibleJourney(label, body) {
    const details = jElement("details", "", "workspace-advanced");
    details.append(jElement("summary", label), body);
    return details;
}
