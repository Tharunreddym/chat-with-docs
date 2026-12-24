"use client";
import { useCallback, useEffect, useState } from "react";
import { listDocuments } from "@/lib/api";
import type { Document, Source } from "@/lib/types";
import ChatWindow from "./components/ChatWindow";
import Sidebar from "./components/Sidebar";
import SourcePanel from "./components/SourcePanel";

export default function Home() {
  const [documents, setDocuments] = useState<Document[] | null>(null);
  const [excluded, setExcluded] = useState<Set<string>>(new Set());
  const [source, setSource] = useState<Source | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setDocuments(await listDocuments());
      setProblem(null);
    } catch (error) {
      setProblem((error as Error).message);
    }
  }, []);

  useEffect(() => {
    const first = setTimeout(refresh, 0);
    return () => clearTimeout(first);
  }, [refresh]);

  const waiting = problem !== null || documents?.some((d) => d.status === "processing");
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(refresh, problem ? 4000 : 1000);
    return () => clearInterval(timer);
  }, [waiting, problem, refresh]);

  const ready = documents?.filter((d) => d.status === "ready") ?? [];
  const selected = ready.filter((d) => !excluded.has(d.id));

  function toggle(id: string) {
    const next = new Set(excluded);
    if (!next.delete(id)) next.add(id);
    setExcluded(next);
  }

  return (
    <div className={`app ${source ? "with-source" : ""}`}>
      <Sidebar documents={documents} excluded={excluded} problem={problem} onChanged={refresh} onToggle={toggle} />
      <ChatWindow selected={selected} hasDocuments={ready.length > 0} openSource={source} onOpenSource={setSource} />
      {source && <SourcePanel key={`${source.chunk_id}:${source.quote}`} source={source} onClose={() => setSource(null)} />}
    </div>
  );
}
