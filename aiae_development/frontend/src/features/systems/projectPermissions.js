/** Repository visibility follows project access; management requires an owner role. */
export function canManageProjectRepository(system, user) {
  if (!system || !user) return false;
  if (user.is_workspace_admin === true) return true;
  const roles = system.currentUserRoles ?? [];
  if (roles.some((role) => ["project_owner", "technical_owner"].includes(role))) return true;
  return user.workspace_role === "technical_owner" && roles.length > 0;
}
