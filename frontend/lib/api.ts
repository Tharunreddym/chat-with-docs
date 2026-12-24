import { readEvents } from "./stream";
import type { Document, Message, Source, StreamEvent } from "./types";

const BASE = "/api";

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(BASE + path, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new Error("The server cannot be reached. Check your connection.");
  }
  if (response.ok) return response;
  const detail = await response.json().then((body) => body.detail, () => null);
  throw new Error(typeof detail === "string" ? detail : "The server has a problem. Try again in a moment.");
}

export async function uploadDocument(file: File): Promise<Document> {
  const form = new FormData();
  form.append("file", file);
  return (await request("/documents/upload", { method: "POST", body: form })).json();
}

export async function listDocuments(): Promise<Document[]> {
  return (await (await request("/documents")).json()).documents;
}

export const deleteDocument = (id: string) => request(`/documents/${id}`, { method: "DELETE" });

const pageUrl = (source: Source, part = "") =>
  `/documents/${source.document_id}/pages/${source.page}${part}?${new URLSearchParams({ chunk: String(source.chunk_id), quote: source.quote ?? "" })}`;

export async function readPage(source: Source): Promise<{ text: string; highlight: [number, number] | null }> {
  return (await request(pageUrl(source))).json();
}

export const pageImageUrl = (source: Source) => BASE + pageUrl(source, "/image");

export async function* askQuestion(messages: Message[], documentIds: string[], signal: AbortSignal): AsyncGenerator<StreamEvent> {
  const response = await request("/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages: messages.map(({ role, content }) => ({ role, content })), document_ids: documentIds }),
    signal,
  });
  if (response.body) yield* readEvents(response.body);
}
