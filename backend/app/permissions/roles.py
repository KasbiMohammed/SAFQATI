"""RBAC: roles to permission mapping (section 19).

Permissions are checked server-side on every endpoint. The frontend never
decides access by itself.
"""

from app.models.company import MemberRole

# Permission catalog (kept coarse-grained; refine per module as features land)
PERMISSIONS = {
    "company:read",
    "company:update",
    "company:delete",
    "members:read",
    "members:manage",
    "profile:read",
    "profile:update",
    "tenders:read",
    "tenders:import",
    "tenders:update",
    "notifications:read",
    "matching:read",
    "matching:run",
    "documents:read",
    "documents:write",
    "documents:delete",
    "analyses:read",
    "analyses:run",
    "opportunities:read",
    "opportunities:write",
    "opportunities:delete",
    "billing:read",
    "billing:manage",
    "audit:read",
    "admin:access",
}

_ALL = frozenset(PERMISSIONS)

ROLE_PERMISSIONS: dict[MemberRole, frozenset[str]] = {
    MemberRole.OWNER: _ALL,
    MemberRole.ADMIN: _ALL - {"company:delete", "billing:manage", "admin:access"},
    MemberRole.SALES_MANAGER: frozenset({
        "company:read", "profile:read",
        "tenders:read", "notifications:read", "matching:read", "matching:run",
        "documents:read", "analyses:read", "analyses:run",
        "opportunities:read", "opportunities:write",
        "members:read",
    }),
    MemberRole.TECH_MANAGER: frozenset({
        "company:read", "profile:read", "profile:update",
        "tenders:read", "notifications:read", "matching:read",
        "documents:read", "documents:write",
        "analyses:read", "analyses:run",
        "opportunities:read", "opportunities:write",
        "members:read",
    }),
    MemberRole.ADMIN_MANAGER: frozenset({
        "company:read", "profile:read",
        "documents:read", "documents:write", "documents:delete",
        "members:read",
        "notifications:read",
        "opportunities:read",
    }),
    MemberRole.CONSULTANT: frozenset({
        "company:read", "profile:read",
        "tenders:read", "notifications:read", "matching:read",
        "documents:read",
        "analyses:read",
        "opportunities:read",
    }),
}

# Roles allowed to invite/manage members
MEMBER_MANAGEMENT_ROLES = frozenset({MemberRole.OWNER, MemberRole.ADMIN})

# Roles allowed to edit the company profile
PROFILE_EDIT_ROLES = frozenset({
    MemberRole.OWNER,
    MemberRole.ADMIN,
    MemberRole.TECH_MANAGER,
})


def has_permission(role: MemberRole, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def member_can_manage_members(role: MemberRole) -> bool:
    return role in MEMBER_MANAGEMENT_ROLES


def member_can_edit_profile(role: MemberRole) -> bool:
    return role in PROFILE_EDIT_ROLES
