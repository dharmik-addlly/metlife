import { createElement } from "react";

export const bold = (line) => line.split(/(\*\*[^*]+\*\*)/g).map((part, index) =>
  part.startsWith("**") ? createElement("strong", { key: index }, part.slice(2, -2)) : part,
);
