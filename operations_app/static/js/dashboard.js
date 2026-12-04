const menuButton = document.getElementById(
    "menuButton"
);

const sidebar = document.getElementById(
    "sidebar"
);

const sidebarOverlay = document.getElementById(
    "sidebarOverlay"
);

const refreshButton = document.getElementById(
    "refreshButton"
);

const currentDate = document.getElementById(
    "currentDate"
);

const dashboardMessage = document.getElementById(
    "dashboardMessage"
);


let messageTimer = null;


function showMessage(message) {

    if (!dashboardMessage) {

        return;

    }

    clearTimeout(messageTimer);

    dashboardMessage.textContent = message;

    dashboardMessage.hidden = false;

    messageTimer = setTimeout(() => {

        dashboardMessage.hidden = true;

    }, 3500);

}


function setSidebar(open) {

    if (!sidebar || !menuButton || !sidebarOverlay) {

        return;

    }

    sidebar.classList.toggle(
        "open",
        open
    );

    sidebarOverlay.hidden = !open;

    menuButton.setAttribute(
        "aria-expanded",
        String(open)
    );

}


if (menuButton && sidebar) {

    menuButton.addEventListener("click", () => {

        setSidebar(
            !sidebar.classList.contains("open")
        );

    });

}


if (sidebarOverlay) {

    sidebarOverlay.addEventListener("click", () => {

        setSidebar(false);

    });

}


document.addEventListener("keydown", (event) => {

    if (event.key === "Escape") {

        setSidebar(false);

    }

});


window.addEventListener("resize", () => {

    if (window.innerWidth > 850) {

        setSidebar(false);

    }

});


if (currentDate) {

    currentDate.textContent =
        new Intl.DateTimeFormat(
            "en-IN",
            {
                weekday: "short",
                day: "numeric",
                month: "short",
                year: "numeric",
                timeZone: "Asia/Kolkata"
            }
        ).format(new Date());

}


function formatDate(value) {

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {

        return "Date unavailable";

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


document.querySelectorAll(".event-date").forEach(
    (element) => {

        element.textContent = formatDate(
            element.dataset.date
        );

    }
);


function createElement(
    tag,
    className,
    text
) {

    const element = document.createElement(tag);

    if (className) {

        element.className = className;

    }

    if (text !== undefined) {

        element.textContent = String(text);

    }

    return element;

}


function renderRecords(
    containerId,
    items,
    type
) {

    const container = document.getElementById(
        containerId
    );

    if (!container) {

        return;

    }

    container.replaceChildren();

    if (!items.length) {

        container.appendChild(
            createElement(
                "div",
                "empty-state",
                "No records available."
            )
        );

        return;

    }

    items.forEach((item) => {

        const record = createElement(
            "div",
            "record"
        );

        const details = createElement(
            "div",
            "record-details"
        );

        if (type === "activity") {

            record.appendChild(
                createElement(
                    "div",
                    "record-icon",
                    "◷"
                )
            );

            details.appendChild(
                createElement(
                    "strong",
                    "",
                    item.action
                )
            );

            details.appendChild(
                createElement(
                    "small",
                    "",
                    formatDate(item.created_at)
                )
            );

            record.appendChild(details);

            const outcomeClass =
                item.outcome === "success"
                    ? "event-outcome success"
                    : "event-outcome failure";

            record.appendChild(
                createElement(
                    "span",
                    outcomeClass,
                    item.outcome
                )
            );

        } else {

            record.appendChild(
                createElement(
                    "div",
                    "record-icon",
                    item.code.slice(0, 5)
                )
            );

            details.appendChild(
                createElement(
                    "strong",
                    "",
                    item.name
                )
            );

            details.appendChild(
                createElement(
                    "small",
                    "",
                    type === "branch"
                        ? item.city
                        : item.service
                )
            );

            record.appendChild(details);

            record.appendChild(
                createElement(
                    "span",
                    "active-label",
                    "Active"
                )
            );

        }

        container.appendChild(record);

    });

}


async function refreshDashboard() {

    if (!refreshButton) {

        return;

    }

    refreshButton.disabled = true;

    refreshButton.textContent = "Refreshing...";

    try {

        const response = await fetch(
            "/api/v1/browser/dashboard",
            {
                method: "GET",
                credentials: "same-origin",
                cache: "no-store"
            }
        );

        if (response.status === 401) {

            window.location.replace("/login");

            return;

        }

        if (!response.ok) {

            throw new Error(
                "Unable to refresh dashboard."
            );

        }

        const data = await response.json();

        if (!data.is_admin || !data.stats) {

            window.location.reload();

            return;

        }

        document.querySelectorAll(
            "[data-stat]"
        ).forEach((element) => {

            const key = element.dataset.stat;

            if (
                Object.prototype.hasOwnProperty.call(
                    data.stats,
                    key
                )
            ) {

                element.textContent =
                    data.stats[key];

            }

        });

        renderRecords(
            "departmentList",
            data.departments,
            "department"
        );

        renderRecords(
            "branchList",
            data.branches,
            "branch"
        );

        renderRecords(
            "activityList",
            data.recent_activity,
            "activity"
        );

        showMessage(
            "Dashboard updated successfully."
        );

    } catch (error) {

        showMessage(
            "Unable to refresh. Please try again."
        );

    } finally {

        refreshButton.disabled = false;

        refreshButton.textContent =
            "Refresh data";

    }

}


if (refreshButton) {

    refreshButton.addEventListener(
        "click",
        refreshDashboard
    );

}

(() => {
    const link=document.querySelector('a[href="/dashboard/notifications"]');
    if(!link)return;
    const badge=document.createElement('small');
    badge.hidden=true;
    link.append(badge);
    async function refreshUnread(){
        if(document.hidden)return;
        try{
            const response=await fetch('/api/v1/business/notifications/unread',{credentials:'same-origin',cache:'no-store'});
            if(!response.ok)return;
            const data=await response.json();
            badge.textContent=data.unread>99?'99+':String(data.unread);
            badge.hidden=!data.unread;
            badge.setAttribute('aria-label',String(data.unread)+' unread notifications');
        }catch{}
    }
    refreshUnread();
    setInterval(refreshUnread,30000);
    document.addEventListener('visibilitychange',refreshUnread);
})();

// Deliberate, development-only organization reset.
(function () {
 const button = document.getElementById("adminResetButton");
 if (!button) return;
 fetch("/api/v1/integration/reset-availability", {credentials:"same-origin", cache:"no-store"}).then(r=>r.ok?r.json():null).then(d=>{if(d?.enabled) document.getElementById("adminResetPanel").hidden=false;}).catch(()=>{});
 button.addEventListener("click", async()=>{
  if(window.prompt("Permanently clear ALL linked customer enquiries, communication records, lead approvals, assignments and appointments for the development organization? Staff, inventory, accounts and audit logs remain. Type RESET to continue.")!=="RESET") return;
  button.disabled=true;
  try {const r=await fetch("/api/v1/integration/reset",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json","Accept":"application/json"},body:JSON.stringify({confirmation:"RESET"})});const d=await r.json();if(!r.ok)throw new Error(typeof d.detail==="string"?d.detail:"Reset failed");window.location.reload();}
  catch(e){document.getElementById("adminResetStatus").textContent=e.message;button.disabled=false;}
 });
})();
