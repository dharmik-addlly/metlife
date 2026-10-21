import { createSessionStore } from "../../../util/sessionStore";

/**
 * Edits made in the code editor.
 *
 * They live outside React because the editor is opened from the diff, closed
 * and reopened — a file you have changed must still hold your changes when you
 * come back to it, and the diff beside it has to show them.
 *
 * Each file holds the text as it is now and the text as it was saved, so the
 * editor can tell an unsaved change from a saved one. `paths` holds where a
 * file sits after it has been renamed or moved, `deleted` holds the files the
 * reviewer took out of the build, and `newFiles` holds the ones they added.
 */
export const editorProgress = createSessionStore(() => ({
  files: {},
  newFiles: [],
  paths: {},
  deleted: {},
  folders: [],
}));

/** The one workspace the editor and the diff both read and write. */
export const EDITOR_KEY = "workspace";

/** The text of a file as it stands, saved edits included. */
export const contentFor = (file, store) =>
  store.files[file.id]?.content ?? file.after;

/** True when the file holds changes that have not been saved. */
export const isDirty = (file, store) => {
  const entry = store.files[file.id];

  return Boolean(entry && entry.content !== entry.saved);
};

/** True when the file holds a saved edit. */
export const hasEdit = (file, store) =>
  Boolean(store.files[file.id] && store.files[file.id].saved !== null);

/** True when the reviewer has taken the file out of the build. */
export const isDeleted = (file, store) => Boolean(store.deleted?.[file.id]);

/** Where a file sits, once it has been renamed or moved. */
export const pathFor = (file, store) => {
  const path = store.paths?.[file.id];

  if (!path) return `${file.dir}${file.name}`;

  const parts = path.split("/").filter(Boolean);
  const name = parts.pop() ?? file.name;
  const dir = parts.length ? `${parts.join("/")}/` : "";

  return `${dir}${name}`;
};

export const setContent = (fileId, content) =>
  editorProgress.write(EDITOR_KEY, (current) => ({
    ...current,
    files: {
      ...current.files,
      [fileId]: {
        content,
        saved: current.files[fileId]?.saved ?? null,
      },
    },
  }));

export const saveContent = (fileId, content) =>
  editorProgress.write(EDITOR_KEY, (current) => ({
    ...current,
    files: {
      ...current.files,
      [fileId]: {
        content,
        saved: content,
      },
    },
  }));

/** Throw the edits away and go back to the code AIAE produced. */
export const revertContent = (fileId) =>
  editorProgress.write(EDITOR_KEY, (current) => {
    const files = { ...current.files };
    delete files[fileId];

    return { ...current, files };
  });

/**
 * A file the reviewer created in the editor.
 *
 * It is kept apart from the changed files AIAE produced, so the diff can tell
 * a file that was already in the build from one the reviewer added to it.
 */
export const createFile = (path) => {
  const trimmed = path.trim().replace(/^\/+/, "");
  const parts = trimmed.split("/").filter(Boolean);
  const name = parts.pop() ?? "";
  const dir = parts.length ? `${parts.join("/")}/` : "";

  const file = {
    id: `new:${trimmed}`,
    name,
    dir,
    status: "A",
    before: "",
    after: "",
  };

  editorProgress.write(EDITOR_KEY, (current) => ({
    ...current,
    files: {
      ...current.files,
      [file.id]: { content: "", saved: "" },
    },
    newFiles: [...(current.newFiles ?? []), file],
  }));

  return file;
};

/** Take a file the reviewer created back out of the editor. */
export const removeFile = (fileId) =>
  editorProgress.write(EDITOR_KEY, (current) => {
    const files = { ...current.files };
    delete files[fileId];

    const paths = { ...current.paths };
    delete paths[fileId];

    return {
      ...current,
      files,
      paths,
      newFiles: (current.newFiles ?? []).filter((file) => file.id !== fileId),
    };
  });

/**
 * Where a file sits after it has been renamed or moved.
 *
 * The path is kept beside the file rather than in it, so the file the build
 * produced is still the one the diff is measured against.
 */
export const setPath = (fileId, path) => {
  const trimmed = path.trim().replace(/^\/+/, "");
  const parts = trimmed.split("/").filter(Boolean);
  const name = parts.pop() ?? "";
  const dir = parts.length ? `${parts.join("/")}/` : "";

  editorProgress.write(EDITOR_KEY, (current) => ({
    ...current,
    paths: { ...current.paths, [fileId]: trimmed },
    newFiles: (current.newFiles ?? []).map((file) =>
      file.id === fileId ? { ...file, name, dir } : file,
    ),
  }));
};

/** Take a file out of the build. */
export const deleteFile = (fileId) =>
  editorProgress.write(EDITOR_KEY, (current) => {
    const isNew = (current.newFiles ?? []).some((file) => file.id === fileId);

    if (isNew) {
      const files = { ...current.files };
      delete files[fileId];

      const paths = { ...current.paths };
      delete paths[fileId];

      return {
        ...current,
        files,
        paths,
        newFiles: current.newFiles.filter((file) => file.id !== fileId),
      };
    }

    return {
      ...current,
      deleted: { ...current.deleted, [fileId]: true },
    };
  });

/** Put a deleted file back into the build. */
export const restoreFile = (fileId) =>
  editorProgress.write(EDITOR_KEY, (current) => {
    const deleted = { ...current.deleted };
    delete deleted[fileId];

    return { ...current, deleted };
  });

/** A folder path, always with the trailing slash the tree works in. */
const folderPath = (path) => {
  const trimmed = path.trim().replace(/^\/+/, "").replace(/\/+$/, "");

  return trimmed ? `${trimmed}/` : "";
};

/**
 * A folder the reviewer created.
 *
 * A folder with no files in it does not show in a tree built from the files
 * alone, so the folders that were made are kept here and drawn in.
 */
export const createFolder = (path) => {
  const dir = folderPath(path);

  editorProgress.write(EDITOR_KEY, (current) => ({
    ...current,
    folders: (current.folders ?? []).includes(dir)
      ? current.folders
      : [...(current.folders ?? []), dir],
  }));

  return dir;
};

/** Take a folder the reviewer created out of the tree. */
export const removeFolder = (path) => {
  const dir = folderPath(path);

  editorProgress.write(EDITOR_KEY, (current) => ({
    ...current,
    folders: (current.folders ?? []).filter(
      (entry) => entry !== dir && !entry.startsWith(dir),
    ),
  }));
};

/** Move a folder the reviewer created to another path. */
export const moveFolder = (from, to) => {
  const source = folderPath(from);
  const target = folderPath(to);

  editorProgress.write(EDITOR_KEY, (current) => ({
    ...current,
    folders: (current.folders ?? []).map((entry) => {
      if (entry === source) return target;
      if (entry.startsWith(source)) return target + entry.slice(source.length);

      return entry;
    }),
  }));
};
