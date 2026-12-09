/**
 * Backend source-category rules for the documents the app can upload.
 *
 * These mirror `GET /source-categories`; a category is used only when the
 * uploaded extension is in that category's `allowed_extensions`, so the browser
 * never posts a file the backend will reject on category grounds.
 */

export const CATEGORY_EXTENSIONS = {
  business_requirements: [".pdf", ".docx", ".txt", ".md", ".html", ".htm"],
  business_rules: [".pdf", ".docx", ".txt", ".md", ".xlsx", ".xls", ".csv", ".json"],
  questionnaire: [".xlsx", ".xls", ".csv", ".docx", ".pdf"],
  response_sheet: [".xlsx", ".xls", ".csv"],
  data_sample: [".xlsx", ".xls", ".csv", ".json"],
  meeting_transcript: [".txt", ".md", ".docx", ".pdf", ".vtt", ".srt"],
  architecture_document: [".pdf", ".docx", ".pptx", ".vsdx"],
  data_mapping: [".xlsx", ".xls", ".csv", ".json", ".pdf"],
  general_document: [
    ".pdf",
    ".docx",
    ".xlsx",
    ".xls",
    ".csv",
    ".txt",
    ".md",
    ".html",
    ".htm",
  ],
};

export function extensionOf(filename = "") {
  const parts = String(filename).split(".");
  return parts.length > 1 ? `.${parts.pop().toLowerCase()}` : "";
}

function allowed(category, extension, categories) {
  const active = (categories ?? []).filter(
    (item) => item?.active !== false && item?.category_key,
  );

  if (active.length) {
    const match = active.find((item) => item.category_key === category);
    return Boolean(match?.allowed_extensions?.includes(extension));
  }

  return Boolean(
    category && CATEGORY_EXTENSIONS[category]?.includes(extension),
  );
}

export function uploadCategoryOptions(keys, categories, filename) {
  const active = categories.filter((item) => item?.active !== false && item?.category_key);
  const extension = filename ? extensionOf(filename) : null;
  return keys.flatMap((category_key) => {
    const category = active.length
      ? active.find((item) => item.category_key === category_key)
      : { category_key, allowed_extensions: CATEGORY_EXTENSIONS[category_key] ?? [] };
    return category && (!extension || category.allowed_extensions?.includes(extension)) ? [category] : [];
  });
}

/** Best category for a document added outside the creation groups. */
export function inferSourceCategory(filename, categories) {
  const extension = extensionOf(filename);

  if (
    [".vtt", ".srt"].includes(extension) &&
    allowed("meeting_transcript", extension, categories)
  ) {
    return "meeting_transcript";
  }
  if (allowed("data_sample", extension, categories)) return "data_sample";
  if (allowed("business_requirements", extension, categories)) {
    return "business_requirements";
  }
  if (allowed("architecture_document", extension, categories)) {
    return "architecture_document";
  }
  if (allowed("meeting_transcript", extension, categories)) {
    return "meeting_transcript";
  }
  return allowed("general_document", extension, categories)
    ? "general_document"
    : null;
}
