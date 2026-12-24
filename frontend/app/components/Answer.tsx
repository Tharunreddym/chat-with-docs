import { Fragment } from "react";
import { parseBlocks, type Block, type Inline } from "@/lib/markdown";
import type { Message, Source } from "@/lib/types";

interface Props {
  message: Message;
  openSource: Source | null;
  onOpenSource: (source: Source) => void;
}

export default function Answer({ message, openSource, onOpenSource }: Props) {
  const sources = new Map(message.sources?.map((s) => [s.number, s]));

  const inline = (parts: Inline[]) =>
    parts.map((part, i) => {
      if (part.kind === "bold") return <strong key={i}>{part.text}</strong>;
      if (part.kind === "code") return <code key={i}>{part.text}</code>;
      if (part.kind !== "citation") return <Fragment key={i}>{part.text}</Fragment>;
      const source = sources.get(part.number);
      if (!source) return null;
      return (
        <button
          key={i} className="citation" aria-pressed={source.chunk_id === openSource?.chunk_id}
          aria-label={`Source ${part.number}: ${source.filename}, page ${source.page}`} onClick={() => onOpenSource(source)}
        >
          {part.number}
        </button>
      );
    });

  const block = (b: Block, i: number) => {
    if (b.kind === "code") return <pre key={i}>{b.text}</pre>;
    if (b.kind === "list") {
      const items = b.items.map((item, n) => <li key={n}>{inline(item)}</li>);
      return b.ordered ? <ol key={i}>{items}</ol> : <ul key={i}>{items}</ul>;
    }
    const lines = b.lines.map((line, n) => <Fragment key={n}>{n > 0 && <br />}{inline(line)}</Fragment>);
    if (b.kind === "heading") return <h3 key={i}>{lines}</h3>;
    return b.kind === "quote" ? <blockquote key={i}>{lines}</blockquote> : <p key={i}>{lines}</p>;
  };

  const cited = (message.cited ?? []).map((n) => sources.get(n)).filter((s) => s !== undefined);
  return (
    <div className="answer">
      {message.content ? parseBlocks(message.content).map(block) : message.state === "streaming" && <p className="quiet" role="status">Searching your documents</p>}
      {message.error && <p className="problem" role="alert">{message.error}</p>}
      {message.state === "stopped" && <p className="quiet">Stopped</p>}
      {cited.length > 0 && (
        <ul className="sources" aria-label="Sources">
          {cited.map((s) => (
            <li key={s.number}>
              <button onClick={() => onOpenSource(s)} aria-pressed={s.chunk_id === openSource?.chunk_id}>
                <span className="number">{s.number}</span> {s.filename}, {s.kind === "pdf" ? "page" : "part"} {s.page}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
