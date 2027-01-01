const referencePattern =
  /\[((?:\\.|[^\\\]\n])+?)\s+\|\s+([\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12})\]/gi;

export function readEvidence(value) {
  const references = new Map();
  const text = value.replace(referencePattern, (_, rawName, id) => {
    const name = rawName.replace(/\\([`*_<>()[\]])/g, "$1").trim();
    references.set(id, { id, name });
    return "";
  });
  return { text, references: [...references.values()] };
}
