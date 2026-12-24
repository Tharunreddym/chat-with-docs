"use client";
import { useEffect, useRef, useState } from "react";
import { askQuestion } from "@/lib/api";
import type { Document, Message, Source } from "@/lib/types";
import Answer from "./Answer";

interface Props {
  selected: Document[];
  hasDocuments: boolean;
  openSource: Source | null;
  onOpenSource: (source: Source) => void;
}

const STORE = "docchat.messages";

function load(): Message[] {
  try {
    return JSON.parse(localStorage.getItem(STORE) ?? "[]");
  } catch {
    return [];
  }
}

export default function ChatWindow({ selected, hasDocuments, openSource, onOpenSource }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const stop = useRef<AbortController | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const follow = useRef(true);

  useEffect(() => {
    const timer = setTimeout(() => setMessages(load()), 0);
    return () => clearTimeout(timer);
  }, []);
  useEffect(() => {
    // Stay at the end while text arrives, unless the reader scrolled up.
    if (follow.current && list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [messages]);

  function update(id: string, change: (m: Message) => Partial<Message>) {
    setMessages((old) => old.map((m) => (m.id === id ? { ...m, ...change(m) } : m)));
  }
  function remember() {
    setMessages((now) => {
      try {
        localStorage.setItem(STORE, JSON.stringify(now.slice(-40)));
      } catch {
        // A full or blocked storage only means the talk is gone after a reload.
      }
      return now;
    });
  }

  async function send() {
    const question = input.trim();
    if (!question || busy || !selected.length) return;
    const id = crypto.randomUUID();
    const talk: Message[] = [...messages.filter((m) => m.content), { id: crypto.randomUUID(), role: "user", content: question }];
    follow.current = true;
    setMessages([...talk, { id, role: "assistant", content: "", state: "streaming" }]);
    setInput("");
    setBusy(true);
    stop.current = new AbortController();
    try {
      let finished = false;
      for await (const event of askQuestion(talk, selected.map((d) => d.id), stop.current.signal)) {
        if (event.type === "sources") update(id, () => ({ sources: event.sources }));
        if (event.type === "token") update(id, (m) => ({ content: m.content + event.content }));
        if (event.type === "error") throw new Error(event.error);
        if (event.type === "done") {
          finished = true;
          update(id, (m) => ({
            cited: event.cited,
            sources: m.sources?.map((s) => ({ ...s, quote: event.quotes[s.number] })),
            state: undefined,
          }));
        }
      }
      if (!finished) throw new Error("The answer was cut off. Ask again.");
    } catch (error) {
      update(id, () => (stop.current?.signal.aborted ? { state: "stopped" } : { state: undefined, error: (error as Error).message }));
    }
    remember();
    setBusy(false);
  }

  function clear() {
    setMessages([]);
    localStorage.removeItem(STORE);
  }

  const place = !hasDocuments ? "Add a document first" : !selected.length ? "Tick a document to search" : "Ask about your documents";
  return (
    <main className="chat">
      <header className="chat-header">
        <p>{selected.length ? `Searching ${selected.length} document${selected.length === 1 ? "" : "s"}` : place}</p>
        {messages.length > 0 && !busy && <button className="plain" onClick={clear}>New chat</button>}
      </header>

      <div
        className="messages" ref={list}
        onScroll={(e) => { const el = e.currentTarget; follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }}
      >
        {messages.length === 0 ? (
          <div className="empty">
            <h1>{hasDocuments ? "What do you want to know?" : "Ask your documents"}</h1>
            <p>
              {hasDocuments
                ? "Every answer comes with numbers. Click one to see the exact passage on its page."
                : "Add a PDF or Word file. Answers show the exact passage they come from."}
            </p>
          </div>
        ) : (
          messages.map((m) =>
            m.role === "user"
              ? <p key={m.id} className="question">{m.content}</p>
              : <Answer key={m.id} message={m} openSource={openSource} onOpenSource={onOpenSource} />,
          )
        )}
      </div>

      <form className="ask" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <textarea
          aria-label="Your question" placeholder={place} value={input} rows={1} maxLength={4000}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send();
            }
          }}
        />
        {busy
          ? <button type="button" onClick={() => stop.current?.abort()}>Stop</button>
          : <button type="submit" disabled={!input.trim() || !selected.length}>Ask</button>}
      </form>
    </main>
  );
}
