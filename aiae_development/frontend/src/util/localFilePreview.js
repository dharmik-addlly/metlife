const MAX_FILE_BYTES = 20 * 1024 * 1024;
const MAX_XML_BYTES = 16 * 1024 * 1024;
const TEXT_LIMIT = 40000;

const elements = (node, name) => [...node.getElementsByTagNameNS("*", name)];
const extensionOf = (name) => name.split(".").at(-1)?.toLowerCase();
const textResult = (text) => ({ kind: "text", text: text.slice(0, TEXT_LIMIT), truncated: text.length > TEXT_LIMIT });
const checkAbort = (signal) => signal?.throwIfAborted();

function decode(bytes) {
  const encoding = bytes[0] === 255 && bytes[1] === 254 ? "utf-16le"
    : bytes[0] === 254 && bytes[1] === 255 ? "utf-16be" : "utf-8";
  return new TextDecoder(encoding).decode(bytes);
}

function xml(bytes) {
  if (!bytes) throw new Error("The document is missing readable content.");
  const text = decode(bytes);
  if (/<!DOCTYPE/i.test(text)) throw new Error("This document cannot be previewed safely.");
  const document = new DOMParser().parseFromString(text, "application/xml");
  if (document.getElementsByTagName("parsererror").length) throw new Error("The document could not be read.");
  return document;
}

function paragraphs(document) {
  return elements(document, "p").map((paragraph) => elements(paragraph, "t").map((text) => text.textContent).join(""))
    .filter((text) => text.trim()).join("\n\n");
}

async function officeFiles(file, signal) {
  const { unzip } = await import("fflate");
  const bytes = new Uint8Array(await file.arrayBuffer());
  checkAbort(signal);
  return new Promise((resolve, reject) => {
    let expanded = 0;
    let entries = 0;
    const abort = () => { terminate(); reject(signal.reason); };
    const terminate = unzip(bytes, {
      filter: ({ name, originalSize }) => {
        if (++entries > 5000) throw new Error("This document has too many parts to preview.");
        const selected = /^(word\/document\.xml|xl\/(workbook\.xml|sharedStrings\.xml|_rels\/workbook\.xml\.rels|worksheets\/sheet\d+\.xml)|ppt\/(presentation\.xml|_rels\/presentation\.xml\.rels|slides\/slide\d+\.xml))$/.test(name);
        if (selected) {
          expanded += originalSize;
          if (!Number.isSafeInteger(originalSize) || originalSize < 0 || expanded > MAX_XML_BYTES) {
            throw new Error("This document is too large to preview. Download the original to read it.");
          }
        }
        return selected;
      },
    }, (error, files) => {
      signal?.removeEventListener("abort", abort);
      if (error) reject(new Error("Could not read this document. It may be damaged, encrypted, or too large to preview."));
      else resolve(files);
    });
    signal?.addEventListener("abort", abort, { once: true });
  });
}

/** Resolve only internal workbook/presentation parts; no links are fetched. */
function relatedParts(files, folder, root, tag, fallbackPattern) {
  const fallback = Object.keys(files).filter((name) => fallbackPattern.test(name))
    .sort((a, b) => a.localeCompare(b, undefined, { numeric: true })).map((path) => ({ path }));
  const relations = files[`${folder}/_rels/${root}.rels`];
  if (!files[`${folder}/${root}`] || !relations) return fallback;
  const targets = new Map(elements(xml(relations), "Relationship")
    .filter((item) => item.getAttribute("TargetMode") !== "External")
    .map((item) => {
      const target = item.getAttribute("Target") ?? "";
      return [item.getAttribute("Id"), target.startsWith("/") ? target.slice(1) : `${folder}/${target.replace(/^\.\//, "")}`];
    }));
  const parts = elements(xml(files[`${folder}/${root}`]), tag).map((item) => ({
    name: item.getAttribute("name"),
    path: targets.get(item.getAttributeNS("http://schemas.openxmlformats.org/officeDocument/2006/relationships", "id")),
  })).filter((part) => files[part.path]);
  return parts.length ? parts : fallback;
}

function workbookText(files) {
  const strings = files["xl/sharedStrings.xml"]
    ? elements(xml(files["xl/sharedStrings.xml"]), "si").map((item) => elements(item, "t").map((text) => text.textContent).join("")) : [];
  const sheets = relatedParts(files, "xl", "workbook.xml", "sheet", /^xl\/worksheets\/sheet\d+\.xml$/);
  return sheets.map(({ name, path }, index) => {
    const rows = elements(xml(files[path]), "row");
    return [`${name || `Sheet ${index + 1}`}`, ...rows.slice(0, 1000).map((row) => {
      const values = [];
      for (const cell of elements(row, "c")) {
        const letters = (cell.getAttribute("r") ?? "").match(/^[A-Z]+/i)?.[0];
        const column = letters ? [...letters.toUpperCase()].reduce((n, letter) => n * 26 + letter.charCodeAt(0) - 64, 0) - 1 : values.length;
        if (column > 255) continue;
        const value = elements(cell, "v")[0]?.textContent ?? "";
        const type = cell.getAttribute("t");
        values[column] = type === "s" ? strings[Number(value)] ?? ""
          : type === "inlineStr" ? elements(cell, "t").map((text) => text.textContent).join("")
            : type === "b" ? value === "1" ? "True" : "False" : value;
      }
      return values.join("\t");
    }), ...(rows.length > 1000 ? ["[Additional rows omitted from preview]"] : [])].join("\n");
  }).join("\n\n");
}

/** Read a selected browser File without uploading or storing it on the server. */
export async function readLocalFilePreview(file, signal) {
  checkAbort(signal);
  if (!file.size) throw new Error("This file is empty.");
  if (file.size > MAX_FILE_BYTES) throw new Error("This file exceeds the 20 MB preview limit.");
  const extension = extensionOf(file.name);
  if (extension === "pdf") return { kind: "pdf" };
  if (["txt", "csv"].includes(extension)) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    checkAbort(signal);
    return textResult(decode(bytes));
  }
  if (!["docx", "xlsx", "pptx"].includes(extension)) return { kind: "unsupported" };
  const files = await officeFiles(file, signal);
  checkAbort(signal);
  if (extension === "docx") return textResult(paragraphs(xml(files["word/document.xml"])));
  if (extension === "xlsx") return textResult(workbookText(files));
  const slides = relatedParts(files, "ppt", "presentation.xml", "sldId", /^ppt\/slides\/slide\d+\.xml$/);
  return textResult(slides.map(({ path }, index) => `Slide ${index + 1}\n${paragraphs(xml(files[path]))}`).join("\n\n"));
}
