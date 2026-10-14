"""Stable defaults and event names for the foundation lifecycle."""

DEFAULT_WORKSPACE_KEY = "india"
DEFAULT_REGION_CODE = "IN"
DEFAULT_ENVIRONMENT = "development"
DEFAULT_LIFECYCLE_TEMPLATE = "aiae-standard"
DEFAULT_CREATOR_SYSTEM_ROLE = "technical_owner"

DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 100

EVENT_WORKSPACE_SEEDED = "workspace.seeded"
EVENT_WORKSPACE_MEMBER_ADDED = "workspace.member_added"
EVENT_WORKSPACE_MEMBER_UPDATED = "workspace.member_updated"
EVENT_WORKSPACE_MEMBER_REACTIVATED = "workspace.member_reactivated"
EVENT_WORKSPACE_MEMBER_REVOKED = "workspace.member_revoked"
EVENT_SYSTEM_CREATED = "system.created"
EVENT_SYSTEM_UPDATED = "system.updated"
EVENT_SYSTEM_MEMBER_ADDED = "system.member_added"
EVENT_SYSTEM_MEMBER_REACTIVATED = "system.member_reactivated"
EVENT_SYSTEM_VERSION_CREATED = "system.version_created"
EVENT_SYSTEM_VERSION_ACTIVATED = "system.version_activated"
