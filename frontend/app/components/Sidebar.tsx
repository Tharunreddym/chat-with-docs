"use client";
import { useRef, useState } from "react";
import { deleteDocument, uploadDocument } from "@/lib/api";
import type { Document } from "@/lib/types";

interface Props {
  documents: Document[] | null;
  excluded: Set<string>;
  problem: string | null;
  onChanged: () => Promise<void>;
  onToggle: (id: string) => void;
}

function describe(document: Document): string {
  if (document.status === "processing") return "Reading the text";
  if (document.status === "failed") return document.error ?? "This file could not be read.";
  const unit = document.kind === "pdf" ? "page" : "part";
  return `${document.page_count} ${unit}${document.page_count === 1 ? "" : "s"}`;
}

export default function Sidebar({ documents, excluded, problem, onChanged, onToggle }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(0);
  const [errors, setErrors] = useState<string[]>([]);
  const [over, setOver] = useState(false);

  async function upload(files: FileList | null) {
    setErrors([]);
    for (const file of Array.from(files ?? [])) {
      setUploading((n) => n + 1);
      try {
        await uploadDocument(file);
        await onChanged();
      } catch (error) {
        setErrors((old) => [...old, `${file.name}: ${(error as Error).message}`]);
      } finally {
        setUploading((n) => n - 1);
      }
    }
    if (input.current) input.current.value = "";
  }

  async function remove(id: string) {
    try {
      await deleteDocument(id);
    } catch (error) {
      setErrors([(error as Error).message]);
    }
    await onChanged();
  }

  return (
    <aside className="sidebar">
      <p className="logo">DocChat</p>
      <input
        ref={input} type="file" id="file" multiple accept=".pdf,.docx,.txt,.md" className="hidden-input"
        onChange={(e) => upload(e.target.files)}
      />
      <label
        htmlFor="file" className={`drop ${over ? "over" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}
      >
        <strong>{uploading ? "Uploading" : "Add documents"}</strong>
        <span>PDF, Word, text or Markdown</span>
      </label>
      {[...errors, ...(problem ? [problem] : [])].map((text) => <p key={text} className="problem" role="alert">{text}</p>)}

      {documents?.length === 0 && <p className="quiet">Only this browser can see the files you add.</p>}
      <ul className="documents">
        {documents?.map((d) => {
          const id = `document-${d.id}`;
          return (
            <li key={d.id} className={d.status}>
              {d.status === "ready"
                ? <input type="checkbox" id={id} checked={!excluded.has(d.id)} onChange={() => onToggle(d.id)} />
                : <span className="state" aria-hidden="true" />}
              <label htmlFor={id}>
                <span className="filename" title={d.filename}>{d.filename}</span>
                <span className="about">{describe(d)}</span>
              </label>
              <button className="remove" aria-label={`Delete ${d.filename}`} onClick={() => remove(d.id)}>
                <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 3l8 8M11 3l-8 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>
              </button>
            </li>
          );
        })}
      </ul>
    </aside>
  );
}
