"""Project a runner profile into the public contract used by Architecture and Build.

Execution uses the original profile. Selection, coding and verification see
only the supported capabilities and symbolic environment names.
"""

import re

from model.api.v1.build_runtime import BuildRuntimeProfile

_FIELDS = {
    "id",
    "required_files",
    "developer_test_globs",
    "verification_file_globs",
    "developer_reports",
    "acceptance_reports",
    "allow_project_commands",
    "allowed_executables",
    "backend_feature_versions",
    "platform_verification_capabilities",
    "dependency_network",
    "memory_mb",
    "workspace_mb",
}
_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PRIVATE_ARGUMENT = re.compile(
    r"(?:^|[-_])(?:pass(?:word|wd)?|secret|token|api[-_]?key|authorization|credentials?)$",
    re.IGNORECASE,
)
_ENDPOINT = re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s\"'<>]+")


def public_text(profile: BuildRuntimeProfile, value: str) -> str:
    """Remove runner endpoints and literal copies of configured values in prose."""
    value = _ENDPOINT.sub("[runner endpoint]", value)
    for private in sorted(set(profile.environment.values()), key=len, reverse=True):
        if not private or private not in value:
            continue
        if len(private) < 4:
            value = re.sub(
                r"(?<!\w)" + re.escape(private) + r"(?!\w)", "[runner value]", value
            )
        else:
            value = value.replace(private, "[runner value]")
    return value


def public_commands(profile: BuildRuntimeProfile) -> list[dict]:
    """Preserve command indices, stages and report placeholders, never run these."""
    commands = []
    for command in profile.commands:
        args = []
        hide_next = False
        for arg in command.argv:
            flag, separator, _ = arg.partition("=")
            private = bool(_PRIVATE_ARGUMENT.search(flag))
            if hide_next:
                args.append("[runner value]")
            elif private and separator:
                args.append(flag + "=[runner value]")
            else:
                args.append(public_text(profile, arg))
            hide_next = private and not separator and not hide_next
        commands.append(dict(stage=command.stage, cwd=command.cwd, argv=args))
    return commands


def public_profile(profile: BuildRuntimeProfile, *, selection: bool = False) -> dict:
    """Allowlist public settings. Keep host paths and environment values local."""
    result = profile.model_dump(mode="json", include=_FIELDS)
    result["instructions"] = public_text(profile, profile.instructions)
    result["commands"] = public_commands(profile)
    result["environment_keys"] = sorted(
        k for k in profile.environment if _VARIABLE.fullmatch(k)
    )
    result["managed_paths"] = sorted(profile.managed_files)
    if selection:
        result["description"] = public_text(profile, profile.description)
    return result
