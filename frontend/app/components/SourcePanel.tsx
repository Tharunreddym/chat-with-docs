"use client";
import { useEffect, useRef, useState } from "react";
import { pageImageUrl, readPage } from "@/lib/api";
import type { Source } from "@/lib/types";

/** The page behind a citation. PDFs show the real page, other files their text. */
export default function SourcePanel({ source, onClose }: { source: Source; onClose: () => void }) {
  const [page, setPage] = useState<{ text: string; highlight: [number, number] | null } | null>(null);
  const [problem, setProblem] = useState("");
  const [asText, setAsText] = useState(source.kind !== "pdf");
  const mark = useRef<HTMLElement>(null);

  useEffect(() => {
    readPage(source).then(setPage, (e: Error) => setProblem(e.message));
  }, [source]);
  useEffect(() => mark.current?.scrollIntoView({ block: "center" }), [page, asText]);
  useEffect(() => {
    const close = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [onClose]);

  const [from, to] = page?.highlight ?? [0, 0];
  return (
    <section className="source" aria-label="Source">
      <header>
        <h2><span className="number">{source.number}</span> {source.filename}</h2>
        <button className="plain" onClick={onClose}>Close</button>
      </header>
      <div className="source-bar">
        <span>{source.kind === "pdf" ? "Page" : "Part"} {source.page}</span>
        {source.kind === "pdf" && !problem && <button className="plain" onClick={() => setAsText(!asText)}>{asText ? "Show the page" : "Show as text"}</button>}
      </div>
      <div className="source-body">
        {problem && <p className="problem">{problem === "Page not found." ? "This document was deleted." : problem}</p>}
        {!problem && !asText && (
          // eslint-disable-next-line @next/next/no-img-element -- drawn by our API, with the visitor's cookie
          <img src={pageImageUrl(source)} alt={`Page ${source.page} with the passage marked: ${source.quote ?? source.text}`} />
        )}
        {!problem && asText && page && (
          <p className="page-text">{page.text.slice(0, from)}<mark ref={mark}>{page.text.slice(from, to)}</mark>{page.text.slice(to)}</p>
        )}
      </div>
    </section>
  );
}
