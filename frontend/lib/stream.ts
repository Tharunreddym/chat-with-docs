import type { StreamEvent } from "./types.ts";

/** Reads server-sent events from a response. Events may be cut anywhere by the network. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = done ? "" : (parts.pop() ?? "");
      for (const part of parts) if (part.startsWith("data: ")) yield JSON.parse(part.slice(6)) as StreamEvent;
      if (done) return;
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}
