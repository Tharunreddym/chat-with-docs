export interface Document {
  id: string;
  filename: string;
  kind: "pdf" | "docx" | "txt" | "md";
  status: "processing" | "ready" | "failed";
  error: string | null;
  page_count: number;
  chunk_count: number;
  size_bytes: number;
  uploaded_at: string;
}

export interface Source {
  number: number;
  chunk_id: number;
  document_id: string;
  filename: string;
  kind: Document["kind"];
  page: number;
  text: string;
  /** The sentence that backs the claim, once the answer is complete. */
  quote?: string;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  cited?: number[];
  state?: "streaming" | "stopped";
  error?: string;
}

export type StreamEvent =
  | { type: "sources"; sources: Source[]; question: string }
  | { type: "token"; content: string }
  | { type: "done"; cited: number[]; quotes: Record<string, string> }
  | { type: "error"; error: string };
