"use strict";

const AUTH_API = "/api/v1/auth";


function getElement(id) {
    return document.getElementById(id);
}


function setStatus(id, message, type = "") {
    const element = getElement(id);

    if (!element) {
        return;
    }

    element.textContent = message;
    element.className = `form-status ${type}`;
}


async function apiRequest(path, method = "GET", data = null) {

    const options = {
        method: method,
        credentials: "same-origin",
        cache: "no-store",
        headers: {
            "Accept": "application/json",
            "X-Ivory-Request": "1"
        }
    };

    if (data !== null) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(data);
    }

    const response = await fetch(path, options);

    let result;

    try {
        result = await response.json();
    } catch {
        result = {};
    }

    if (!response.ok) {

        let message = "Something went wrong. Please try again.";

        if (typeof result.detail === "string") {

            message = result.detail;

        } else if (Array.isArray(result.detail)) {

            message = result.detail
                .map(item => item.msg)
                .join(". ");
        }

        const error = new Error(message);
        error.status = response.status;

        throw error;
    }

    return result;
}


function initializeNavigation() {

    const menuToggle = getElement("menuToggle");
    const navigation = getElement("navigation");

    if (!menuToggle || !navigation) {
        return;
    }

    menuToggle.addEventListener("click", () => {

        const isOpen = navigation.classList.toggle("open");

        menuToggle.setAttribute(
            "aria-expanded",
            String(isOpen)
        );

    });

    navigation.querySelectorAll("a").forEach(link => {

        link.addEventListener("click", () => {

            navigation.classList.remove("open");

            menuToggle.setAttribute(
                "aria-expanded",
                "false"
            );

        });

    });

}


function initializePasswordToggles() {

    document.querySelectorAll("[data-password]")
        .forEach(button => {

            button.addEventListener("click", () => {

                const input = getElement(
                    button.dataset.password
                );

                if (!input) {
                    return;
                }

                const show = input.type === "password";

                input.type = show ? "text" : "password";

                button.textContent = show ? "Hide" : "Show";

            });

        });

}


async function updateAccountNavigation() {

    const accountLink = getElement("accountLink");

    if (!accountLink) {
        return;
    }

    try {

        const account = await apiRequest(
            `${AUTH_API}/me`
        );

        if (account.role === "customer") {

            accountLink.textContent = "My workspace ↗";

            accountLink.href = "/website/dashboard";
        } else if (["manager", "admin"].includes(account.role)) {
            accountLink.textContent = "Staff workspace ↗";
            accountLink.href = "/website/staff";
        }

    } catch {

        accountLink.textContent = "Sign in ↗";

        accountLink.href = "/website/login";

    }

}


function initializeRegistration() {

    const form = getElement("registerForm");

    if (!form) {
        return;
    }

    form.addEventListener("submit", async event => {

        event.preventDefault();

        const button = form.querySelector(
            'button[type="submit"]'
        );

        const password = getElement(
            "registerPassword"
        ).value;

        const confirmation = getElement(
            "confirmPassword"
        ).value;

        if (password !== confirmation) {

            setStatus(
                "registerStatus",
                "Passwords do not match.",
                "error"
            );

            return;
        }

        const payload = {
            full_name: getElement("fullName").value.trim(),
            email: getElement("registerEmail").value.trim(),
            phone: getElement("phone").value.trim(),
            password: password
        };

        button.disabled = true;
        button.textContent = "Creating account...";

        setStatus(
            "registerStatus",
            "Creating your Ivory account..."
        );

        try {

            await apiRequest(
                `${AUTH_API}/register`,
                "POST",
                payload
            );

            form.reset();

            window.location.replace(
                "/website/login?registered=1"
            );

        } catch (error) {

            setStatus(
                "registerStatus",
                error.message,
                "error"
            );

        } finally {

            button.disabled = false;
            button.textContent = "Create account ↗";

        }

    });

}


function initializeLogin() {

    const form = getElement("loginForm");

    if (!form) {
        return;
    }

    const parameters = new URLSearchParams(
        window.location.search
    );

    if (parameters.get("registered") === "1") {

        setStatus(
            "loginStatus",
            "Account created successfully. You can now sign in.",
            "success"
        );

    }

    form.addEventListener("submit", async event => {

        event.preventDefault();

        const button = form.querySelector(
            'button[type="submit"]'
        );

        const payload = {
            email: getElement("email").value.trim(),
            password: getElement("password").value
        };

        button.disabled = true;
        button.textContent = "Signing in...";

        setStatus(
            "loginStatus",
            "Checking your account..."
        );

        try {

            const account = await apiRequest(
                `${AUTH_API}/login`,
                "POST",
                payload
            );

            if (!["customer", "manager", "admin"].includes(account.role)) {
                await apiRequest(`${AUTH_API}/logout`, "POST");
                throw new Error("This account does not have access to the current workspace.");
            }
            form.reset();
            window.location.replace(account.role === "customer" ? "/website/dashboard" : "/website/staff");

        } catch (error) {

            setStatus(
                "loginStatus",
                error.message,
                "error"
            );

        } finally {

            button.disabled = false;
            button.textContent = "Sign in ↗";

        }

    });

}


async function initializeDashboard() {

    const dashboard = getElement("dashboardContent");

    if (!dashboard) {
        return;
    }

    dashboard.hidden = true;

    try {

        const account = await apiRequest(
            `${AUTH_API}/me`
        );

        if (account.role !== "customer") {

            setStatus(
                "dashboardStatus",
                "This workspace is for customer accounts.",
                "error"
            );

            return;

        }

        const profile = await apiRequest(
            `${AUTH_API}/customer-profile`
        );

        getElement("customerName").textContent =
            profile.full_name;

        getElement("profileName").textContent =
            profile.full_name;

        getElement("profileEmail").textContent =
            profile.email || "Not provided";

        getElement("profilePhone").textContent =
            profile.phone;

        getElement("profileLanguage").textContent =
            profile.preferred_language === "en"
                ? "English"
                : profile.preferred_language;

        getElement("profileRole").textContent =
            account.role;

        getElement("profileVerification").textContent =
            account.is_email_verified
                ? "Verified"
                : "Not verified";

        setStatus("dashboardStatus", "");

        dashboard.hidden = false;

        await loadEnquiryHistory();
        await loadCommunicationPreferences();

    } catch (error) {

        if (error.status === 401) {

            window.location.replace("/website/login");

            return;
        }

        setStatus(
            "dashboardStatus",
            error.message,
            "error"
        );

    }

}


function initializeLogout() {

    const button = getElement("logoutButton");

    if (!button) {
        return;
    }

    button.addEventListener("click", async () => {

        button.disabled = true;
        button.textContent = "Signing out...";

        try {

            await apiRequest(
                `${AUTH_API}/logout`,
                "POST"
            );

            window.location.replace("/website/login");

        } catch (error) {

            if (error.status === 401) {

                window.location.replace("/website/login");

                return;
            }

            setStatus(
                "dashboardStatus",
                error.message,
                "error"
            );

            button.disabled = false;
            button.textContent = "Sign out";

        }

    });

}


function initializeEnquiryPreview() {

    const form = getElement("enquiryForm");

    const requirement = getElement("requirement");

    const serviceType = getElement("serviceType");

    if (!form || !requirement || !serviceType) {
        return;
    }

    const characterCount = getElement("characterCount");

    const accountLink = getElement("enquiryAccountLink");
    const locationBox = getElement("locationSuggestions");
    const citySelect = getElement("preferredCity");
    const localitySelect = getElement("preferredLocality");
    if (locationBox && citySelect && localitySelect) {
        apiRequest("/api/v1/customer/locations").then(data => {
            if (!data.locations?.length) return;
            for (const item of data.locations) citySelect.add(new Option(item.city, item.city));
            citySelect.addEventListener("change", () => {
                localitySelect.replaceChildren(new Option("Any locality", ""));
                for (const name of data.locations.find(i => i.city === citySelect.value)?.localities || []) localitySelect.add(new Option(name, name));
            });
            getElement("useListedLocation").addEventListener("click", () => {
                if (!citySelect.value) return;
                const selected = [localitySelect.value, citySelect.value].filter(Boolean).join(", ");
                const text = requirement.value.trim() + ` Preferred location: ${selected}.`;
                if (text.length > 2000) {setStatus("enquiryStatus", "Please shorten your description before adding the location.", "error"); return;}
                requirement.value = text.trim(); updateCharacterCount(); requirement.focus();
            });
            locationBox.hidden = false;
        }).catch(() => {});
    }

    function updateCharacterCount() {

        characterCount.textContent =
            String(requirement.value.length);

    }

    requirement.addEventListener(
        "input",
        updateCharacterCount
    );

    document.querySelectorAll("[data-prompt]")
        .forEach(button => {

            button.addEventListener("click", () => {

                requirement.value =
                    button.dataset.prompt;

                if (button.dataset.serviceType) {

                    serviceType.value =
                        button.dataset.serviceType;

                }

                updateCharacterCount();

                requirement.focus();

            });

        });

    document.querySelectorAll("[data-service]")
        .forEach(link => {

            link.addEventListener("click", () => {

                requirement.value =
                    link.dataset.service;

                const text =
                    link.dataset.service.toLowerCase();

                if (text.includes("interior")) {

                    serviceType.value = "interiors";

                } else if (text.includes("construction")) {

                    serviceType.value = "construction";

                } else {

                    serviceType.value = "real_estate";

                }

                updateCharacterCount();

            });

        });

    form.addEventListener("submit", async event => {

        event.preventDefault();

        const text = requirement.value.trim();

        const button = getElement("submitEnquiry");

        accountLink.hidden = true;

        if (text.length < 10) {

            setStatus(
                "enquiryStatus",
                "Please describe your requirement in more detail.",
                "error"
            );

            return;

        }

        const payload = {
            requirement_text: text,

            service_type: serviceType.value || null,

            communication_preferences: {

                whatsapp:
                    getElement("consentWhatsapp").checked,

                phone:
                    getElement("consentPhone").checked,

                email:
                    getElement("consentEmail").checked

            }
        };

        button.disabled = true;

        button.textContent = "Submitting enquiry...";

        setStatus(
            "enquiryStatus",
            "Saving your requirement..."
        );

        try {

            await apiRequest(
                "/api/v1/customer/enquiries",
                "POST",
                payload
            );

            form.reset();

            updateCharacterCount();

            setStatus(
                "enquiryStatus",
                "Your enquiry has been saved and scheduled for automatic processing.",
                "success"
            );

            accountLink.href = "/website/dashboard";

            accountLink.textContent =
                "View my enquiries ↗";

            accountLink.hidden = false;

        } catch (error) {

            if (error.status === 401) {

                setStatus(
                    "enquiryStatus",
                    "Please sign in before submitting your enquiry.",
                    "error"
                );

                accountLink.href = "/website/login";

                accountLink.textContent =
                    "Sign in to submit your enquiry ↗";

                accountLink.hidden = false;

            } else {

                setStatus(
                    "enquiryStatus",
                    error.message,
                    "error"
                );

            }

        } finally {

            button.disabled = false;

            button.textContent =
                "Submit my enquiry ↗";

        }

    });

    updateCharacterCount();

}


document.addEventListener("DOMContentLoaded", () => {

    initializeNavigation();

    initializePasswordToggles();

    initializeRegistration();

    initializeLogin();

    initializeLogout();

    initializeEnquiryPreview();

    initializeDashboard();

    updateAccountNavigation();

});


window.addEventListener("pageshow", event => {

    if (event.persisted) {

        initializeDashboard();

        updateAccountNavigation();

    }

});


window.addEventListener("pagehide", () => {

    const dashboard = getElement("dashboardContent");

    if (dashboard) {

        dashboard.hidden = true;

    }

});

const ENQUIRY_API = "/api/v1/customer/enquiries";

const ENQUIRY_PAGE_SIZE = 20;

let enquiryOffset = 0;


function formatServiceName(value) {

    const services = {
        real_estate: "Real Estate",
        interiors: "Interior Designing",
        construction: "Construction",
        renovation: "Renovation",
        architecture: "Architecture",
        consultation: "Consultation"
    };

    return services[value] || "General enquiry";

}


function formatEnquiryDate(value) {

    const date = new Date(value);

    return date.toLocaleString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit"
    });

}

function createEnquiryCard(enquiry) {

    const card = document.createElement("article");

    card.className = "enquiry-item";

    const header = document.createElement("div");

    header.className = "enquiry-item-header";

    const title = document.createElement("h3");

    title.textContent = formatServiceName(
        enquiry.service_type
    );

    const status = document.createElement("span");

    status.className = "enquiry-status";

    status.textContent = enquiry.status.replace(
        /_/g,
        " "
    );

    header.append(
        title,
        status
    );

    const requirement = document.createElement("p");

    requirement.className = "enquiry-requirement";

    requirement.textContent =
        enquiry.requirement_text;

    const metadata = document.createElement("div");

    metadata.className = "enquiry-meta";

    const date = document.createElement("span");

    date.textContent =
        `Submitted: ${formatEnquiryDate(enquiry.created_at)}`;

    const reference = document.createElement("span");

    reference.textContent =
        `Reference: ${enquiry.id.slice(0, 8).toUpperCase()}`;

    metadata.append(
        date,
        reference
    );

    const analysisButton = document.createElement("button");

    analysisButton.type = "button";

    analysisButton.className =
        "button button-small analyze-button";

    analysisButton.textContent =
        "Analyze requirement";

    const analysisPanel = document.createElement("div");

    analysisPanel.className =
        "requirement-analysis";

    analysisPanel.hidden = true;

    analysisPanel.setAttribute(
        "aria-live",
        "polite"
    );

    analysisButton.addEventListener(
        "click",
        async () => {

            analysisButton.disabled = true;

            analysisButton.textContent =
                "Analyzing...";

            analysisPanel.hidden = false;

            analysisPanel.textContent =
                "Understanding your requirements...";

            try {

                const result = await apiRequest(
                    `${ENQUIRY_API}/${enquiry.id}/analyze`,
                    "POST"
                );

                renderRequirementAnalysis(
                    analysisPanel,
                    result
                );

                analysisButton.textContent =
                    "Analysis completed";

            } catch (error) {

                analysisPanel.textContent =
                    error.message;

                analysisButton.textContent =
                    "Try again";

                if (error.status === 401) {

                    window.location.replace(
                        "/website/login"
                    );

                }

            } finally {

                analysisButton.disabled = false;

            }

        }
    );

    card.append(header, requirement, metadata);
    const overview = document.createElement("div");
    overview.className = "workspace-live-summary";
    overview.textContent = "Connecting to your specialist…";
    card.append(overview);
    const matches = createMatchingSection(enquiry);
    const recommendation = createRecommendationSection(enquiry);
    const automation = createAutomationSection(enquiry);
    const journey = createJourneySection(enquiry);
    const incoming = createIncomingCommunicationSection(enquiry);
    const tabs = document.createElement("div"); tabs.className = "enquiry-tabs";
    const panels = [];
    function addTab(name, content, selected = false) {
        const panel = document.createElement("div"); panel.className = "enquiry-tab-panel"; panel.hidden = !selected;
        const tab = document.createElement("button"); tab.type = "button"; tab.textContent = name;
        tab.classList.toggle("selected", selected); tab.setAttribute("aria-pressed", String(selected));
        panel.append(...content); tabs.append(tab); panels.push({tab,panel});
        tab.addEventListener("click", () => {for (const item of panels) {const on = item.tab === tab; item.panel.hidden = !on; item.tab.classList.toggle("selected",on); item.tab.setAttribute("aria-pressed",String(on));} if (name === "My specialist & appointments") journey.dispatchEvent(new Event("workspace:open")); });
        return panel;
    }
    const advanced = document.createElement("details"); advanced.className = "workspace-advanced";
    const label = document.createElement("summary"); label.textContent = "Advanced tools & history";
    const snapshotNote = document.createElement("p"); snapshotNote.className = "small-note"; snapshotNote.textContent = "Saved recommendations reflect the inventory at the time they were generated. Update the recommendation to save the latest options.";
    advanced.append(label, analysisButton, analysisPanel, snapshotNote, automation, recommendation, createCommunicationSection(enquiry));
    const options = addTab("Property options", [matches], true);
    const connection = addTab("My specialist & appointments", [journey]);
    const feedback = addTab("Send feedback", [incoming]);
    const tools = addTab("More", [advanced]);
    card.append(tabs, options, connection, feedback, tools);
    if (typeof monitorWorkspaceEnquiry === "function") monitorWorkspaceEnquiry(card, enquiry, overview, status, matches);
    return card;

}


async function loadEnquiryHistory() {

    const history = getElement("enquiryHistory");

    const previousButton = getElement(
        "previousEnquiries"
    );

    const nextButton = getElement(
        "nextEnquiries"
    );

    const pageInfo = getElement(
        "enquiryPageInfo"
    );

    if (!history) {
        return;
    }
    stopAutomationPolling();

    history.replaceChildren();

    previousButton.disabled = true;

    nextButton.disabled = true;

    pageInfo.textContent = "";

    setStatus(
        "enquiryHistoryStatus",
        "Loading your enquiries..."
    );

    try {

        const result = await apiRequest(
            `${ENQUIRY_API}?limit=${ENQUIRY_PAGE_SIZE}&offset=${enquiryOffset}`
        );

        history.replaceChildren();

        if (result.items.length === 0) {

            const empty = document.createElement("div");

            empty.className = "enquiry-empty";

            const heading = document.createElement("h3");

            heading.textContent = "No enquiries found.";

            const description = document.createElement("p");

            description.textContent =
                "Submit your property or service requirements to start your journey.";

            empty.append(
                heading,
                description
            );

            history.appendChild(empty);

        } else {

            result.items.forEach(enquiry => {

                history.appendChild(
                    createEnquiryCard(enquiry)
                );

            });

        }

        previousButton.disabled =
            enquiryOffset === 0;

        nextButton.disabled =
            enquiryOffset + ENQUIRY_PAGE_SIZE >= result.total;

        const first = result.items.length
            ? enquiryOffset + 1
            : 0;

        const last = Math.min(
            enquiryOffset + result.items.length,
            result.total
        );

        pageInfo.textContent = `${first}-${last} of ${result.total}`;
        if (getElement("workspaceEnquiryCount")) getElement("workspaceEnquiryCount").textContent = result.total;
        previousButton.parentElement.hidden = result.total <= ENQUIRY_PAGE_SIZE;

        setStatus(
            "enquiryHistoryStatus",
            ""
        );

    } catch (error) {

        if (error.status === 401) {

            window.location.replace(
                "/website/login"
            );

            return;

        }

        setStatus(
            "enquiryHistoryStatus",
            error.message,
            "error"
        );

    }

}


function initializeEnquiryPagination() {

    const previous = getElement(
        "previousEnquiries"
    );

    const next = getElement(
        "nextEnquiries"
    );

    if (!previous || !next) {
        return;
    }

    previous.addEventListener("click", () => {

        enquiryOffset = Math.max(
            0,
            enquiryOffset - ENQUIRY_PAGE_SIZE
        );

        loadEnquiryHistory();

    });

    next.addEventListener("click", () => {

        enquiryOffset += ENQUIRY_PAGE_SIZE;

        loadEnquiryHistory();

    });

}


document.addEventListener(
    "DOMContentLoaded",
    initializeEnquiryPagination
);

function formatMoney(value) {

    if (value === null || value === undefined) {

        return "Not specified";

    }

    return new Intl.NumberFormat("en-IN", {

        style: "currency",

        currency: "INR",

        maximumFractionDigits: 2

    }).format(Number(value));

}


function formatAnalysisValue(value) {

    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {

        return "Not specified";

    }

    return String(value);

}


function renderRequirementAnalysis(
    panel,
    result
) {

    panel.replaceChildren();

    const requirements = result.requirements;

    const heading = document.createElement("h3");

    heading.textContent =
        "Requirement analysis";

    const source = document.createElement("p");

    source.className =
        "analysis-source";

    if (result.provider === "groq") {

        source.textContent =
            "Analyzed using Groq AI";

    } else if (result.fallback_used) {

        source.textContent =
            "Local fallback analysis — AI provider unavailable";

    } else {

        source.textContent =
            "Local rule-based analysis";

    }

    const grid = document.createElement("div");

    grid.className =
        "requirement-grid";

    const fields = [

        [
            "Service",
            formatServiceName(
                requirements.service_type
            )
        ],

        [
            "Customer intent",
            formatAnalysisValue(
                requirements.intent
            )
        ],

        [
            "Property type",
            formatAnalysisValue(
                requirements.property_type
            )
        ],

        [
            "City",
            formatAnalysisValue(
                requirements.city
            )
        ],

        [
            "Locality",
            formatAnalysisValue(
                requirements.location
            )
        ],

        [
            "Minimum budget",
            formatMoney(
                requirements.budget_min
            )
        ],

        [
            "Maximum budget",
            formatMoney(
                requirements.budget_max
            )
        ],

        [
            "Required area",
            requirements.area_sqft !== null
                ? `${Number(requirements.area_sqft).toLocaleString("en-IN")} sqft`
                : "Not specified"
        ],

        [
            "Timeline",
            requirements.timeline_days !== null
                ? `Approximately ${requirements.timeline_days} days`
                : "Not specified"
        ],

        [
            "Bedrooms",
            formatAnalysisValue(
                requirements.bedrooms
            )
        ]

    ];

    fields.forEach(([label, value]) => {

        const field = document.createElement("div");

        const fieldLabel =
            document.createElement("span");

        fieldLabel.textContent = label;

        const fieldValue =
            document.createElement("strong");

        fieldValue.textContent = value;

        field.append(
            fieldLabel,
            fieldValue
        );

        grid.appendChild(field);

    });

    panel.append(
        heading,
        source,
        grid
    );

    if (result.follow_up_questions.length > 0) {

        const questionsHeading =
            document.createElement("h4");

        questionsHeading.textContent =
            "A few details we still need";

        const questions =
            document.createElement("ul");

        questions.className =
            "follow-up-questions";

        result.follow_up_questions.forEach(
            question => {

                const item =
                    document.createElement("li");

                item.textContent = question;

                questions.appendChild(item);

            }
        );

        panel.append(
            questionsHeading,
            questions
        );

    }

    const note = document.createElement("p");

    note.className = "small-note";

    note.textContent =
        "Please review these extracted details. Property availability and recommendations have not yet been checked.";

    panel.appendChild(note);

}
function createMatchingSection(enquiry) {

    const section = document.createElement("div");

    section.className = "matching-section";

    const button = document.createElement("button");

    button.type = "button";

    button.className =
        "button button-small button-outline";

    button.textContent = "Refresh property options";

    const panel = document.createElement("div");

    panel.className = "matching-results";

    panel.hidden = true;

    panel.setAttribute(
        "aria-live",
        "polite"
    );

    button.addEventListener("click", async () => {

        button.disabled = true;

        button.textContent = "Searching inventory...";

        panel.hidden = false;

        panel.textContent =
            "Checking suitable properties...";

        try {

            const result = await apiRequest(

                `${ENQUIRY_API}/${enquiry.id}/matches`

            );

            renderMatchingResults(
                panel,
                result
            );

        } catch (error) {

            if (error.status === 401) {

                window.location.replace(
                    "/website/login"
                );

                return;

            }

            panel.textContent = error.message;

        } finally {

            button.disabled = false;

            button.textContent =
                "Refresh property options";

        }

    });

    section.append(
        button,
        panel
    );

    return section;

}


function createMatchCard(match) {

    const property = match.property;

    const card = document.createElement("article");

    card.className = "property-match-card";

    const header = document.createElement("div");

    header.className = "property-match-header";

    const title = document.createElement("h3");

    title.textContent = property.title;

    const score = document.createElement("span");

    score.className = "property-match-score";

    score.textContent = `${match.score}% match`;

    header.append(
        title,
        score
    );

    const location = document.createElement("p");

    location.className = "property-location";

    location.textContent =
        `${property.location}, ${property.city}`;

    const price = document.createElement("strong");

    price.className = "property-price";

    price.textContent =
        formatMoney(property.price)
        + (
            property.price_basis === "monthly"
                ? " / month"
                : ""
        );

    const details = document.createElement("p");

    details.className = "property-details";

    details.textContent =

        `${Number(property.area_sqft).toLocaleString("en-IN")} sqft`

        + ` · ${property.property_type}`

        + (
            property.bedrooms !== null
                ? ` · ${property.bedrooms} bedrooms`
                : ""
        );

    const progress = document.createElement("div");

    progress.className = "match-progress";

    const progressValue = document.createElement("div");

    progressValue.style.width =
        `${Math.max(0, Math.min(100, Number(match.score)))}%`;

    progress.appendChild(progressValue);

    const reasonsHeading = document.createElement("h4");

    reasonsHeading.textContent = "Why this matches";

    const reasons = document.createElement("ul");

    reasons.className = "match-reasons";

    match.reasons.forEach(reason => {

        const item = document.createElement("li");

        item.textContent = reason;

        reasons.appendChild(item);

    });

    card.append(

        header,

        location,

        price,

        details,

        progress,

        reasonsHeading,

        reasons

    );

    if (match.considerations.length > 0) {

        const considerationHeading =
            document.createElement("h4");

        considerationHeading.textContent =
            "Things to consider";

        const considerations =
            document.createElement("ul");

        considerations.className =
            "match-considerations";

        match.considerations.forEach(value => {

            const item =
                document.createElement("li");

            item.textContent = value;

            considerations.appendChild(item);

        });

        card.append(

            considerationHeading,

            considerations

        );

    }

    return card;

}


function renderMatchingResults(panel, result) {

    panel.replaceChildren();

    const heading = document.createElement("h3");

    heading.textContent = "Inventory matches";

    panel.appendChild(heading);

    if (result.is_demo) {

        const disclaimer = document.createElement("p");

        disclaimer.className = "demo-inventory-notice";

        disclaimer.textContent =

            "Development mode — all properties, prices "

            + "and availability shown here are fictional.";

        panel.appendChild(disclaimer);

    }

    const summary = document.createElement("p");

    summary.className = "matching-summary";

    summary.textContent = result.message;

    panel.appendChild(summary);

    if (result.missing_fields.length > 0) {

        const missing = document.createElement("p");

        missing.className = "matching-summary";

        missing.textContent =

            "Required information: "

            + result.missing_fields

                .map(value => value.replace(/_/g, " "))

                .join(", ");

        panel.appendChild(missing);

    }

    if (result.status !== "matched") {

        return;

    }

    const count = document.createElement("p");

    count.className = "matching-count";

    count.textContent =

        `${result.total_matches} suitable options found. `

        + `Showing ${result.matches.length}.`;

    panel.appendChild(count);

    const grid = document.createElement("div");

    grid.className = "property-match-grid";

    result.matches.forEach(match => {

        grid.appendChild(
            createMatchCard(match)
        );

    });

    panel.appendChild(grid);

}

function createRecommendationSection(enquiry) {

    const section = document.createElement("div");

    section.className = "recommendation-section";

    const actions = document.createElement("div");

    actions.className = "recommendation-actions";

    const generateButton =
        document.createElement("button");

    generateButton.type = "button";

    generateButton.className =
        "button button-small";

    generateButton.textContent =
        "Update recommendation";

    const historyButton =
        document.createElement("button");

    historyButton.type = "button";

    historyButton.className =
        "button button-small button-outline";

    historyButton.textContent =
        "Recommendation history";

    const panel =
        document.createElement("div");

    panel.className =
        "recommendation-panel";

    panel.hidden = true;

    panel.setAttribute(
        "aria-live",
        "polite"
    );

    function setLoading(loading) {

        generateButton.disabled = loading;

        historyButton.disabled = loading;

    }

    function handleError(error) {

        if (error.status === 401) {

            window.location.replace(
                "/website/login"
            );

            return;

        }

        panel.textContent = error.message;

    }

    generateButton.addEventListener(
        "click",
        async () => {

            setLoading(true);

            generateButton.textContent =
                "Preparing recommendation...";

            panel.hidden = false;

            panel.textContent =
                "Preparing your personalized response...";

            try {

                const result = await apiRequest(

                    `${ENQUIRY_API}/${enquiry.id}/recommendations`,

                    "POST"

                );

                renderRecommendation(
                    panel,
                    result
                );

            } catch (error) {

                handleError(error);

            } finally {

                setLoading(false);

                generateButton.textContent =
                    "Update recommendation";

            }

        }
    );

    historyButton.addEventListener(
        "click",
        async () => {

            setLoading(true);

            historyButton.textContent =
                "Loading history...";

            panel.hidden = false;

            panel.textContent =
                "Retrieving your recommendations...";

            try {

                const result = await apiRequest(

                    `${ENQUIRY_API}/${enquiry.id}/recommendations`

                );

                renderRecommendationHistory(
                    panel,
                    result
                );

            } catch (error) {

                handleError(error);

            } finally {

                setLoading(false);

                historyButton.textContent =
                    "Recommendation history";

            }

        }
    );

    actions.append(

        generateButton,

        historyButton

    );

    section.append(

        actions,

        panel

    );

    return section;

}


function createRecommendationMessage(
    message,
    createdAt
) {

    const article =
        document.createElement("article");

    article.className =
        "recommendation-message";

    const header =
        document.createElement("div");

    header.className =
        "recommendation-message-header";

    const icon =
        document.createElement("span");

    icon.className =
        "recommendation-icon";

    icon.textContent = "✳";

    const information =
        document.createElement("div");

    const title =
        document.createElement("strong");

    title.textContent =
        "Hollovest Assistant";

    const date =
        document.createElement("p");

    date.className =
        "recommendation-date";

    date.textContent =
        formatEnquiryDate(createdAt);

    information.append(

        title,

        date

    );

    header.append(

        icon,

        information

    );

    const content =
        document.createElement("p");

    content.className =
        "recommendation-text";

    content.textContent =
        message;

    article.append(

        header,

        content

    );

    return article;

}


function renderRecommendation(
    panel,
    result
) {

    panel.replaceChildren();

    const heading =
        document.createElement("h3");

    heading.textContent =
        "Your personalized recommendation";

    panel.appendChild(heading);

    if (result.is_demo) {

        const notice =
            document.createElement("p");

        notice.className =
            "demo-inventory-notice";

        notice.textContent =
            "Development preview — fictional inventory only.";

        panel.appendChild(notice);

    }

    panel.appendChild(

        createRecommendationMessage(

            result.message,

            result.created_at

        )

    );

    const note =
        document.createElement("p");

    note.className =
        "small-note";

    note.textContent =

        "This recommendation is generated from your "

        + "requirement analysis and inventory matching results. "

        + "No external communication has been sent.";

    panel.appendChild(note);

}


function renderRecommendationHistory(
    panel,
    result
) {

    panel.replaceChildren();

    const heading =
        document.createElement("h3");

    heading.textContent =
        "Recommendation history";

    panel.appendChild(heading);

    if (result.items.length === 0) {

        const empty =
            document.createElement("p");

        empty.className =
            "matching-summary";

        empty.textContent =
            "No recommendations have been generated yet.";

        panel.appendChild(empty);

        return;

    }

    result.items.forEach(item => {

        panel.appendChild(

            createRecommendationMessage(

                item.message,

                item.created_at

            )

        );

    });

    const note =
        document.createElement("p");

    note.className =
        "small-note";

    note.textContent =

        "Historical recommendations may contain outdated "

        + "inventory information. Generate a new recommendation "

        + "to check the current inventory.";

    panel.appendChild(note);

}

const AUTOMATION_STATUS_LABELS = {

    pending: "Waiting for automation worker",

    running: "Analyzing your requirements",

    retry: "Processing will be retried",

    completed: "Your recommendation is ready",

    failed: "Automatic processing could not be completed",

    cancelled: "Automatic processing cancelled",

    not_scheduled: "Manual processing available"

};

function createAutomationSection(enquiry) {

    const section =
        document.createElement("section");

    section.className =
        "automation-section";

    const header =
        document.createElement("div");

    header.className =
        "automation-header";

    const heading =
        document.createElement("h4");

    heading.textContent =
        "Intelligent processing";

    const refresh =
        document.createElement("button");

    refresh.type = "button";

    refresh.className =
        "button button-small button-outline";

    refresh.textContent =
        "Refresh status";

    header.append(

        heading,

        refresh

    );

    const status =
        document.createElement("p");

    status.className =
        "automation-status";

    status.textContent =
        "Checking automation status...";

    status.setAttribute(

        "aria-live",

        "polite"

    );

    const details =
        document.createElement("p");

    details.className =
        "automation-details";

    const progress =
        document.createElement("div");

    progress.className =
        "automation-progress";

    const progressBar =
        document.createElement("div");

    progress.appendChild(
        progressBar
    );

    const resultPanel =
        document.createElement("div");

    resultPanel.className =
        "automatic-recommendation";

    resultPanel.hidden = true;

    let timer = null;

    let loading = false;

    let stopped = false;

    function stopPolling() {

        stopped = true;

        if (timer !== null) {

            clearTimeout(timer);

            timer = null;

        }

        automationObservers.delete(
            stopPolling
        );

    }

    async function checkStatus() {

        if (
            loading ||
            stopped ||
            !section.isConnected
        ) {

            if (!section.isConnected) {

                stopPolling();

            }

            return;

        }

        loading = true;

        refresh.disabled = true;

        if (timer !== null) {

            clearTimeout(timer);

            timer = null;

        }

        try {

            const result = await apiRequest(

                `${ENQUIRY_API}/${enquiry.id}/automation`

            );

            if (
                stopped ||
                !section.isConnected
            ) {

                return;

            }

            section.dataset.status =
                result.status;

            status.textContent =

                AUTOMATION_STATUS_LABELS[result.status]

                || result.status;

            details.textContent =

                result.max_attempts > 0

                ? `Processing attempts: ${result.attempts}/${result.max_attempts}`

                : "";

            const active = [

                "pending",

                "running",

                "retry"

            ].includes(result.status);

            progress.hidden = !active;

            progressBar.classList.toggle(

                "is-processing",

                active

            );

            if (
                result.status === "completed"
            ) {

                const history = await apiRequest(

                    `${ENQUIRY_API}/${enquiry.id}/recommendations`

                );

                if (
                    stopped ||
                    !section.isConnected
                ) {

                    return;

                }

                resultPanel.replaceChildren();

                if (history.items.length > 0) {

                    resultPanel.hidden = false;

                    resultPanel.appendChild(

                        createRecommendationMessage(

                            history.items[0].message,

                            history.items[0].created_at

                        )

                    );

                }

            }

            if (active) {

                timer = setTimeout(

                    checkStatus,

                    5000

                );

            }

        } catch (error) {

            if (stopped) {

                return;

            }

            if (error.status === 401) {

                stopPolling();

                window.location.replace(

                    "/website/login"

                );

                return;

            }

            status.textContent =
                "Unable to check processing status.";

            details.textContent =
                "Use Refresh status to try again.";

        } finally {

            loading = false;

            refresh.disabled = false;

        }

    }

    refresh.addEventListener(

        "click",

        checkStatus

    );

    section.append(

        header,

        status,

        details,

        progress,

        resultPanel

    );

    automationObservers.add(
        stopPolling
    );

    timer = setTimeout(

        checkStatus,

        100

    );

    return section;

}

const automationObservers = new Set();

function stopAutomationPolling() {

    for (const stop of automationObservers) {

        stop();

    }

    automationObservers.clear();

}

window.addEventListener(

    "pagehide",

    stopAutomationPolling

);
const COMMUNICATION_PREFERENCES_API =
    "/api/v1/customer/communication-preferences";


const COMMUNICATION_INPUTS = {

    whatsapp: "preferenceWhatsapp",

    phone: "preferencePhone",

    email: "preferenceEmail"

};


function setCommunicationInputsDisabled(disabled) {

    Object.values(COMMUNICATION_INPUTS)
        .forEach(id => {

            const input = getElement(id);

            if (input) {

                input.disabled = disabled;

            }

        });

}


function renderCommunicationPreferences(preferences) {

    Object.entries(COMMUNICATION_INPUTS)
        .forEach(([channel, id]) => {

            const input = getElement(id);

            if (input) {

                input.checked = Boolean(
                    preferences[channel]
                );

            }

        });

}


async function loadCommunicationPreferences() {

    if (!getElement("communicationPreferences")) {

        return;

    }

    setCommunicationInputsDisabled(true);

    try {

        const result = await apiRequest(
            COMMUNICATION_PREFERENCES_API
        );

        renderCommunicationPreferences(result);

        setCommunicationInputsDisabled(false);

        setStatus(
            "communicationPreferenceStatus",
            ""
        );

    } catch (error) {

        setStatus(
            "communicationPreferenceStatus",
            error.message,
            "error"
        );

        if (error.status === 401) {

            window.location.replace(
                "/website/login"
            );

        }

    }

}


async function updateCommunicationPreference(
    channel,
    granted
) {

    setCommunicationInputsDisabled(true);

    setStatus(
        "communicationPreferenceStatus",
        "Updating your preferences..."
    );

    try {

        const result = await apiRequest(

            COMMUNICATION_PREFERENCES_API,

            "PUT",

            {
                channel: channel,
                granted: granted
            }

        );

        renderCommunicationPreferences(result);

        setCommunicationInputsDisabled(false);

        setStatus(
            "communicationPreferenceStatus",
            "Communication preferences updated successfully.",
            "success"
        );

    } catch (error) {

        if (error.status === 401) {

            window.location.replace(
                "/website/login"
            );

            return;

        }

        await loadCommunicationPreferences();

        setStatus(
            "communicationPreferenceStatus",
            error.message,
            "error"
        );

    }

}


function initializeCommunicationPreferences() {

    Object.entries(COMMUNICATION_INPUTS)
        .forEach(([channel, id]) => {

            const input = getElement(id);

            if (!input) {

                return;

            }

            input.addEventListener(
                "change",
                () => {

                    updateCommunicationPreference(
                        channel,
                        input.checked
                    );

                }
            );

        });

}


function createCommunicationSection(enquiry) {

    const section = document.createElement(
        "section"
    );

    section.className =
        "communication-section";

    const actions = document.createElement(
        "div"
    );

    actions.className =
        "communication-actions";

    const prepareButton = document.createElement(
        "button"
    );

    prepareButton.type = "button";

    prepareButton.className =
        "button button-small button-outline";

    prepareButton.textContent =
        "Prepare WhatsApp preview";

    const historyButton = document.createElement(
        "button"
    );

    historyButton.type = "button";

    historyButton.className =
        "button button-small button-outline";

    historyButton.textContent =
        "Communication history";

    const panel = document.createElement(
        "div"
    );

    panel.className =
        "communication-history-panel";

    panel.hidden = true;

    panel.setAttribute(
        "aria-live",
        "polite"
    );

    function setLoading(loading) {

        prepareButton.disabled = loading;

        historyButton.disabled = loading;

    }

    function handleError(error) {

        if (error.status === 401) {

            window.location.replace(
                "/website/login"
            );

            return;

        }

        panel.textContent = error.message;

    }

    prepareButton.addEventListener(
        "click",
        async () => {

            setLoading(true);

            panel.hidden = false;

            panel.textContent =
                "Preparing WhatsApp preview...";

            try {

                const result = await apiRequest(

                    `${ENQUIRY_API}/${enquiry.id}/whatsapp/prepare`,

                    "POST"

                );

                renderCommunicationHistory(
                    panel,
                    {
                        items: [result]
                    }
                );

            } catch (error) {

                handleError(error);

            } finally {

                setLoading(false);

            }

        }
    );

    historyButton.addEventListener(
        "click",
        async () => {

            setLoading(true);

            panel.hidden = false;

            panel.textContent =
                "Loading communication history...";

            try {

                const result = await apiRequest(

                    `${ENQUIRY_API}/${enquiry.id}/communications`

                );

                renderCommunicationHistory(
                    panel,
                    result
                );

            } catch (error) {

                handleError(error);

            } finally {

                setLoading(false);

            }

        }
    );

    actions.append(
        prepareButton,
        historyButton
    );

    section.append(
        actions,
        panel
    );

    return section;

}


function renderCommunicationHistory(
    panel,
    result
) {

    panel.replaceChildren();

    const heading = document.createElement(
        "h3"
    );

    heading.textContent =
        "Communication history";

    panel.appendChild(heading);

    if (result.items.length === 0) {

        const empty = document.createElement(
            "p"
        );

        empty.textContent =
            "No communication records are available.";

        panel.appendChild(empty);

        return;

    }

    result.items.forEach(dispatch => {

        const card = document.createElement(
            "article"
        );

        card.className =
            "communication-message";

        const header = document.createElement(
            "div"
        );

        header.className =
            "communication-message-header";

        const title = document.createElement(
            "strong"
        );

        title.textContent = dispatch.channel === "phone"
            ? "Telephone simulation"
            : dispatch.purpose.startsWith("follow_up_day_") ? "WhatsApp follow-up" : "WhatsApp acknowledgement";

        const status = document.createElement(
            "span"
        );

        status.className =
            "communication-message-status";

        status.dataset.status =
            dispatch.status;

        const labels = {

            pending: "Pending",

            simulated: "Simulation completed",

            cancelled: "Cancelled",

            failed: "Failed",

            submitted: "Submitted",

            sent: "Sent",

            delivered: "Delivered",

            read: "Read",

            unknown: "Unknown"

        };

        status.textContent =

            labels[dispatch.status]

            || dispatch.status;

        header.append(
            title,
            status
        );

        const content = document.createElement(
            "p"
        );

        content.className =
            "communication-message-text";

        content.textContent =
            dispatch.content;

        const date = document.createElement(
            "p"
        );

        date.className =
            "communication-message-date";

        date.textContent =

            `Created: ${formatEnquiryDate(dispatch.created_at)}`;

        card.append(
            header,
            content,
            date
        );

        if (["simulation", "voice_simulation"].includes(dispatch.provider)) {

            const note = document.createElement(
                "p"
            );

            note.className =
                "small-note";

            note.textContent =
                "Simulation only. No real message or call was sent.";

            card.appendChild(note);

        }

        panel.appendChild(card);

    });

}


document.addEventListener(
    "DOMContentLoaded",
    initializeCommunicationPreferences
);

function createIncomingCommunicationSection(enquiry) {

    const section = document.createElement(
        "section"
    );

    section.className =
        "incoming-communication-section";

    const title = document.createElement(
        "h4"
    );

    title.textContent =
        "Customer responses";

    const note = document.createElement(
        "p"
    );

    note.className =
        "small-note";

    note.textContent =
        "Development simulation. Responses are recorded locally and are not received from live WhatsApp.";

    const input = document.createElement(
        "textarea"
    );

    input.rows = 3;

    input.maxLength = 4096;

    input.placeholder =
        "Example: Yes, I am interested";

    input.className =
        "incoming-message-input";

    input.setAttribute(
        "aria-label",
        "Simulated customer response"
    );

    const actions = document.createElement(
        "div"
    );

    actions.className =
        "communication-actions";

    const sendButton = document.createElement(
        "button"
    );

    sendButton.type = "button";

    sendButton.className =
        "button button-small button-outline";

    sendButton.textContent =
        "Simulate customer response";

    const historyButton = document.createElement(
        "button"
    );

    historyButton.type = "button";

    historyButton.className =
        "button button-small button-outline";

    historyButton.textContent =
        "View response history";

    const status = document.createElement(
        "p"
    );

    status.className =
        "small-note";

    status.setAttribute(
        "role",
        "status"
    );

    const panel = document.createElement(
        "div"
    );

    panel.className =
        "incoming-history-panel";

    panel.hidden = true;

    let pendingMessageId = null;

    let pendingContent = null;

    function setLoading(loading) {

        sendButton.disabled = loading;

        historyButton.disabled = loading;

        input.disabled = loading;

    }

    async function loadHistory() {

        const result = await apiRequest(

            `${ENQUIRY_API}/${enquiry.id}/incoming-communications`

        );

        panel.hidden = false;

        renderIncomingHistory(
            panel,
            result.items
        );

    }

    function handleError(error) {

        status.textContent = error.message;

        if (error.status === 401) {

            window.location.replace(
                "/website/login"
            );

        }

    }

    sendButton.addEventListener(
        "click",
        async () => {

            const content = input.value.trim();

            if (!content) {

                status.textContent =
                    "Enter a customer response.";

                return;

            }

            setLoading(true);

            status.textContent =
                "Processing customer response...";

            try {

                if (
                    pendingMessageId === null
                    || pendingContent !== content
                ) {

                    pendingMessageId =
                        crypto.randomUUID();

                    pendingContent =
                        content;

                }

                const result = await apiRequest(

                    `${ENQUIRY_API}/${enquiry.id}/whatsapp/simulate-incoming`,

                    "POST",

                    {
                        content: content,

                        message_id: pendingMessageId
                    }

                );

                pendingMessageId = null;

                pendingContent = null;

                input.value = "";

                status.textContent =

                    `Response classified as: ${result.classification.replaceAll("_", " ")}`;

                if (
                    result.classification === "opt_out"
                ) {

                    await loadCommunicationPreferences();

                    status.textContent =
                        "WhatsApp permission withdrawn. Pending communication cancelled.";

                }

                await loadHistory();

            } catch (error) {

                handleError(error);

            } finally {

                setLoading(false);

            }

        }
    );

    historyButton.addEventListener(
        "click",
        async () => {

            setLoading(true);

            try {

                await loadHistory();

                status.textContent = "";

            } catch (error) {

                handleError(error);

            } finally {

                setLoading(false);

            }

        }
    );

    actions.append(
        sendButton,
        historyButton
    );

    section.append(
        title,
        note,
        input,
        actions,
        status,
        panel
    );

    return section;

}

function renderIncomingHistory(
    panel,
    items
) {

    panel.replaceChildren();

    if (items.length === 0) {

        const empty = document.createElement(
            "p"
        );

        empty.textContent =
            "No customer responses recorded.";

        panel.appendChild(empty);

        return;

    }

    items.forEach(message => {

        const card = document.createElement(
            "article"
        );

        card.className =
            "incoming-response-card";

        const header = document.createElement(
            "div"
        );

        header.className =
            "communication-message-header";

        const title = document.createElement(
            "strong"
        );

        title.textContent =
            message.is_simulated

            ? "Simulated customer response"

            : "Customer response";

        const classification = document.createElement(
            "span"
        );

        classification.className =
            "response-classification";

        classification.dataset.classification =
            message.classification;

        classification.textContent =

            message.classification.replaceAll("_", " ");

        header.append(
            title,
            classification
        );

        const content = document.createElement(
            "p"
        );

        content.className =
            "communication-message-text";

        content.textContent =
            message.content;

        const date = document.createElement(
            "p"
        );

        date.className =
            "communication-message-date";

        date.textContent =
            formatEnquiryDate(message.received_at);

        card.append(
            header,
            content,
            date
        );

        if (message.requires_review) {

            const review = document.createElement(
                "p"
            );

            review.className =
                "small-note";

            review.textContent =
                "Recorded for further processing or human review.";

            card.appendChild(review);

        }

        panel.appendChild(card);

    });

}