import assert from "node:assert/strict";
import test from "node:test";
import { parseBlocks, parseInline } from "./markdown.ts";
import { readEvents } from "./stream.ts";

const EVENTS = 'data: {"type":"token","content":"Grüße 👋"}\n\ndata: {"type":"done","cited":[1]}\n\n';

test("events survive any cut, even inside a letter", async () => {
  const bytes = new TextEncoder().encode(EVENTS);
  for (let size = 1; size <= bytes.length; size += 1) {
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (let i = 0; i < bytes.length; i += size) controller.enqueue(bytes.slice(i, i + size));
        controller.close();
      },
    });
    const events = [];
    for await (const event of readEvents(body)) events.push(event);
    assert.deepEqual(events, [{ type: "token", content: "Grüße 👋" }, { type: "done", cited: [1] }]);
  }
});

test("citations, bold and code are found inside a line", () => {
  assert.deepEqual(parseInline("It is **two** years [1][12], see `x`."), [
    { kind: "text", text: "It is " },
    { kind: "bold", text: "two" },
    { kind: "text", text: " years " },
    { kind: "citation", number: 1 },
    { kind: "citation", number: 12 },
    { kind: "text", text: ", see " },
    { kind: "code", text: "x" },
    { kind: "text", text: "." },
  ]);
});

test("blocks are recognized and half-finished text never hangs", () => {
  const text = "# Title\nIntro\nmore\n\n- a\n- b\n\n1. c\n\n> quote [1]\n\n```\ncode\n```\nend";
  assert.deepEqual(parseBlocks(text).map((b) => b.kind), ["heading", "paragraph", "list", "list", "quote", "code", "paragraph"]);
  for (let i = 0; i <= text.length; i += 1) parseBlocks(text.slice(0, i));
});
