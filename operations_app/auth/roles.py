from enum import Enum


class UserRole(str, Enum):

    SUPER_ADMIN = "super_admin"

    COMPANY_ADMIN = "company_admin"

    TEAM_LEADER = "team_leader"

    EMPLOYEE = "employee"

    RECEPTIONIST = "receptionist"
