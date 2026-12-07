from operations_app.auth.roles import UserRole


ADMIN_ROLES = {
    UserRole.SUPER_ADMIN.value,
    UserRole.COMPANY_ADMIN.value
}

LEADERSHIP_ROLES = {
    UserRole.SUPER_ADMIN.value,
    UserRole.COMPANY_ADMIN.value,
    UserRole.TEAM_LEADER.value
}

ALL_ROLES = {
    role.value for role in UserRole
}


NAVIGATION_ITEMS = [
    {
        "label": "Overview",
        "symbol": "◫",
        "path": "/dashboard",
        "group": "MAIN WORKSPACE",
        "roles": ALL_ROLES,
        "enabled": True
    },
    {
        "label": "Company",
        "symbol": "▤",
        "path": "/dashboard/company",
        "group": "MAIN WORKSPACE",
        "roles": ADMIN_ROLES,
        "enabled": True
    },
    {
        "label": "Inventory",
        "symbol": "◇",
        "path": "/dashboard/inventory",
        "group": "MAIN WORKSPACE",
        "roles": ADMIN_ROLES,
        "enabled": True
    },
    {
        "label": "Employees",
        "symbol": "◎",
        "path": "/dashboard/employees",
        "group": "MAIN WORKSPACE",
        "roles": ADMIN_ROLES,
        "enabled": True
    },
    {
        "label": "Attendance",
        "symbol": "◷",
        "path": "/dashboard/attendance",
        "group": "MAIN WORKSPACE",
        "roles": ALL_ROLES,
        "enabled": True
    },
    {
        "label": "Reception",
        "symbol": "▣",
        "path": "/dashboard/reception",
        "group": "MAIN WORKSPACE",
        "roles": LEADERSHIP_ROLES | {"receptionist"},
        "enabled": True
    },
    {
        "label": "AI Assignment",
        "symbol": "✧",
        "path": "/dashboard/assignment",
        "group": "MAIN WORKSPACE",
        "roles": ALL_ROLES,
        "enabled": True
    },
    {
        "label": "Lead Approvals",
        "symbol": "✓",
        "path": "/dashboard/approvals",
        "group": "MAIN WORKSPACE",
        "roles": LEADERSHIP_ROLES,
        "enabled": True
    },
    {
        "label": "Appointments",
        "symbol": "▦",
        "path": "/dashboard/appointments",
        "group": "MAIN WORKSPACE",
        "roles": ALL_ROLES,
        "enabled": True
    },
    {
        "label": "Analytics",
        "symbol": "▥",
        "path": "/dashboard/analytics",
        "group": "MAIN WORKSPACE",
        "roles": ADMIN_ROLES,
        "enabled": True
    },
    {
        "label": "User Management",
        "symbol": "♙",
        "path": "/dashboard/users",
        "group": "ADMINISTRATION",
        "roles": ADMIN_ROLES,
        "enabled": True
    },
    {
        "label": "Security Activity",
        "symbol": "⊙",
        "path": "/dashboard/security",
        "group": "ADMINISTRATION",
        "roles": ADMIN_ROLES,
        "enabled": True
    },
    {
        "label": "Account Settings",
        "symbol": "⚙",
        "path": "/dashboard/account",
        "group": "PERSONAL",
        "roles": ALL_ROLES,
        "enabled": True
    }
]


NAVIGATION_ITEMS.insert(5, {"label":"Biometric devices","symbol":"⊙","path":"/dashboard/biometric","group":"MAIN WORKSPACE","roles":ADMIN_ROLES,"enabled":True})
NAVIGATION_ITEMS.insert(2, {"label":"Customers","symbol":"◎","path":"/dashboard/customers","group":"MAIN WORKSPACE","roles":ADMIN_ROLES,"enabled":True})
NAVIGATION_ITEMS.insert(3, {"label":"AI Follow-up","symbol":"✉","path":"/dashboard/ai-follow-up","group":"MAIN WORKSPACE","roles":ADMIN_ROLES,"enabled":True})
NAVIGATION_ITEMS.append({"label":"Customer check-in","symbol":"↳","path":"/dashboard/customer-check-in","group":"MAIN WORKSPACE","roles":LEADERSHIP_ROLES | {"receptionist"},"enabled":True})
NAVIGATION_ITEMS.insert(3, {"label":"Customer requests","symbol":"↗","path":"/dashboard/customer-requests","group":"MAIN WORKSPACE","roles":LEADERSHIP_ROLES | {"receptionist"},"enabled":True})
NAVIGATION_ITEMS.append({"label":"Notifications","symbol":"✉","path":"/dashboard/notifications","group":"PERSONAL","roles":ALL_ROLES,"enabled":True})

NAVIGATION_ITEMS.insert(5, {"label":"Projects","symbol":"▧","path":"/dashboard/projects","group":"MAIN WORKSPACE","roles":ADMIN_ROLES,"enabled":True})


for _item in NAVIGATION_ITEMS:
    if _item['path'] in {'/dashboard/customers','/dashboard/customer-requests','/dashboard/ai-follow-up','/dashboard/customer-check-in','/dashboard/approvals','/dashboard/appointments','/dashboard/reception'}:
        _item['group'] = 'CUSTOMER & LEADS'
    elif _item['path'] in {'/dashboard/projects','/dashboard/inventory','/dashboard/employees','/dashboard/attendance','/dashboard/assignment','/dashboard/biometric'}:
        _item['group'] = 'PROJECTS & OPERATIONS'

PAGE_TITLES = {
    "/dashboard/projects":"Project management",
    "/dashboard/customers":"Customer directory",
    "/dashboard/ai-follow-up":"AI Follow-up",
    "/dashboard/customer-check-in":"Customer check-in",
    "/dashboard/customer-requests":"Customer requests",
    "/dashboard/biometric":"Biometric integration",
    "/dashboard/notifications":"Notifications",
    "/dashboard": "Operations overview",
    "/dashboard/company": "Company management",
    "/dashboard/inventory": "Inventory management",
    "/dashboard/employees": "Employee management",
    "/dashboard/attendance": "Attendance management",
    "/dashboard/reception": "Reception management",
    "/dashboard/assignment": "Intelligent assignment",
    "/dashboard/approvals": "Lead approvals",
    "/dashboard/appointments": "Appointments",
    "/dashboard/analytics": "Business analytics",
    "/dashboard/users": "User management",
    "/dashboard/security": "Security activity",
    "/dashboard/account": "Account settings"
}


def normalize_path(path: str) -> str:

    return path.rstrip("/") or "/"


def get_navigation(role: str, current_path: str):

    role_value = (
        role.value
        if isinstance(role, UserRole)
        else role
    )

    current_path = normalize_path(
        current_path
    )

    groups = {}

    for item in NAVIGATION_ITEMS:

        if role_value not in item["roles"]:

            continue

        group = item["group"]

        if group not in groups:

            groups[group] = []

        groups[group].append({
            "label": item["label"],
            "symbol": item["symbol"],
            "path": item["path"],
            "enabled": item["enabled"],
            "active": (
                item["enabled"]
                and current_path == item["path"]
            )
        })

    return [
        {
            "heading": heading,
            "items": items
        }
        for heading, items in groups.items()
    ]


def get_page_title(path: str):

    return PAGE_TITLES.get(
        normalize_path(path),
        "Hollovest Workspace"
    )


def get_page_breadcrumb(path: str):

    path = normalize_path(path)

    if path == "/dashboard/account":

        return "PERSONAL / ACCOUNT"

    if path in {
        "/dashboard/users",
        "/dashboard/security"
    }:

        return (
            "ADMINISTRATION / "
            + path.split("/")[-1].upper()
        )

    if path == "/dashboard":

        return "WORKSPACE / OVERVIEW"

    return (
        "WORKSPACE / "
        + path.split("/")[-1].upper()
    )


def register_navigation(templates):

    templates.env.globals.update({
        "get_navigation": get_navigation,
        "get_page_title": get_page_title,
        "get_page_breadcrumb": get_page_breadcrumb
    })