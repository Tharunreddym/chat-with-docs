/** The little Markdown that language models use in short answers. Everything else stays plain text. */

export type Inline =
  | { kind: "text" | "bold" | "code"; text: string }
  | { kind: "citation"; number: number };

export type Block =
  | { kind: "paragraph" | "heading" | "quote"; lines: Inline[][] }
  | { kind: "list"; ordered: boolean; items: Inline[][] }
  | { kind: "code"; text: string };

const INLINE = /\*\*(.+?)\*\*|`([^`]+)`|\[(\d+)\]/g;
const BULLET = /^\s*[-*•]\s+/;
const NUMBER = /^\s*\d+[.)]\s+/;

export function parseInline(text: string): Inline[] {
  const out: Inline[] = [];
  let at = 0;
  for (const match of text.matchAll(INLINE)) {
    if (match.index > at) out.push({ kind: "text", text: text.slice(at, match.index) });
    if (match[1]) out.push({ kind: "bold", text: match[1] });
    else if (match[2]) out.push({ kind: "code", text: match[2] });
    else out.push({ kind: "citation", number: Number(match[3]) });
    at = match.index + match[0].length;
  }
  if (at < text.length) out.push({ kind: "text", text: text.slice(at) });
  return out;
}

export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  const lines = text.split("\n");
  for (let i = 0; i < lines.length; ) {
    const line = lines[i];
    if (!line.trim()) {
      i += 1;
    } else if (line.startsWith("```")) {
      const start = (i += 1);
      while (i < lines.length && !lines[i].startsWith("```")) i += 1;
      blocks.push({ kind: "code", text: lines.slice(start, i).join("\n") });
      i += 1;
    } else if (/^#{1,6}\s/.test(line)) {
      blocks.push({ kind: "heading", lines: [parseInline(line.replace(/^#+\s+/, ""))] });
      i += 1;
    } else if (BULLET.test(line) || NUMBER.test(line)) {
      const marker = BULLET.test(line) ? BULLET : NUMBER;
      const items: Inline[][] = [];
      while (i < lines.length && marker.test(lines[i])) items.push(parseInline(lines[i++].replace(marker, "")));
      blocks.push({ kind: "list", ordered: marker === NUMBER, items });
    } else {
      const quote = line.startsWith(">");
      const own: string[] = [];
      while (i < lines.length && lines[i].trim() && lines[i].startsWith(">") === quote && !BULLET.test(lines[i]) && !NUMBER.test(lines[i]) && !/^(#{1,6}\s|```)/.test(lines[i]))
        own.push(lines[i++].replace(/^>\s?/, ""));
      blocks.push({ kind: quote ? "quote" : "paragraph", lines: own.map(parseInline) });
    }
  }
  return blocks;
}
