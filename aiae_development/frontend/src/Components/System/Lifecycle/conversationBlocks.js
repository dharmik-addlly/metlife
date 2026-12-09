const fence = /^\s*(`{3,}|~{3,})\s*([\w-]*)\s*$/;

function cells(line) {
  const text = line.trim();
  if (!text.startsWith("|") || !text.endsWith("|")) return null;
  return text.slice(1, -1).split(/(?<!\\)\|/).map((cell) => cell.trim().replace(/\\\|/g, "|"));
}

function nextLine(lines, index) {
  while (index < lines.length && !lines[index].trim()) index += 1;
  return index;
}

export function conversationBlocks(value) {
  const blocks = [];
  const lines = value.split(/\r?\n/);
  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    if (!line.trim()) continue;
    const marker = line.match(fence);
    if (marker) {
      const code = [];
      for (index += 1; index < lines.length; index += 1) {
        const closing = lines[index].match(fence);
        if (closing && !closing[2] && closing[1].startsWith(marker[1])) break;
        code.push(lines[index]);
      }
      blocks.push({ type: "code", lines: code.join("\n"), language: marker[2] });
      continue;
    }
    const heading = line.match(/^\s*(#{1,6})[ \t]+(.+)$/);
    if (heading) {
      blocks.push({ type: "heading", level: heading[1].length, text: heading[2] });
      continue;
    }
    const header = cells(line);
    if (header?.length >= 2) {
      const dividerIndex = nextLine(lines, index + 1);
      const divider = dividerIndex < lines.length && cells(lines[dividerIndex]);
      if (divider?.length === header.length && divider.every((cell) => /^:?-{2,}:?$/.test(cell))) {
        const rows = [];
        index = dividerIndex;
        for (let next = nextLine(lines, index + 1); next < lines.length; next = nextLine(lines, next + 1)) {
          const row = cells(lines[next]);
          if (row?.length !== header.length) break;
          rows.push(row);
          index = next;
        }
        blocks.push({ type: "table", header, rows });
        continue;
      }
    }
    const listItem = line.match(/^\s*(?:(\d+)[.)]|[-*•])[ \t]+(.+)$/);
    if (listItem) {
      const type = listItem[1] ? "ordered" : "unordered";
      const previous = blocks.at(-1);
      if (previous?.type === type) previous.items.push(listItem[2]);
      else blocks.push({ type, start: Number(listItem[1]) || 1, items: [listItem[2]] });
      continue;
    }
    const previous = blocks.at(-1);
    if (previous?.type === "paragraph" && lines[index - 1]?.trim()) previous.text += ` ${line.trim()}`;
    else blocks.push({ type: "paragraph", text: line.trim() });
  }
  return blocks;
}
