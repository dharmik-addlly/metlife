export const MIN_PROJECT_NAME_LENGTH = 3;
export const MAX_PROJECT_NAME_LENGTH = 100;

export function projectNameError(value) {
  const length = value.trim().length;
  if (!length) return "Enter a project name.";
  if (length < MIN_PROJECT_NAME_LENGTH) return "Project name must be at least 3 characters.";
  if (/^\p{N}/u.test(value.trim())) return "Project name cannot start with a number.";
  if (length > MAX_PROJECT_NAME_LENGTH) return "Project name must be 100 characters or fewer.";
  return "";
}
