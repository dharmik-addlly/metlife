const repositoryHint = "Enter the repository as owner/repository, for example your-team/todo-app.";
const tokenHint = "Enter a valid GitHub personal access token starting with github_pat_ or ghp_.";

export function validateRepository(repository, token) {
  const errors = {};
  if (repository.length > 255 || !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repository)) errors.repository_full_name = repositoryHint;
  if (token.length < 20 || token.length > 512 || !/^(github_pat_[A-Za-z0-9_]+|ghp_[A-Za-z0-9]{36})$/.test(token)) errors.token = tokenHint;
  return errors;
}

export function repositoryErrors(error) {
  if (!error) return {};
  const data = error.response?.data ?? error.data;
  const errors = {};
  if (Array.isArray(data?.detail)) {
    for (const issue of data.detail) {
      const field = issue.loc?.at(-1);
      if (field === "repository_full_name") errors[field] = repositoryHint;
      else if (field === "token") errors[field] = tokenHint;
    }
    if (Object.keys(errors).length) return errors;
  }
  errors.connection = typeof data?.detail === "string" ? data.detail
    : typeof data?.message === "string" ? data.message
      : error.code === "ECONNABORTED" ? "The connection timed out. Please try again."
        : !error.response && !error.status ? "Could not reach the server. Check your connection and try again."
          : "The repository could not be connected. Check the repository name and token permissions, then try again.";
  return errors;
}
