#!/usr/bin/env node
/**
 * Local-only gateway for manually checking App -> feedback Pages flow.
 *
 * It runs the real Worker handler (validation, AES-256-GCM, KV envelope,
 * export/ack) on Node with an in-memory KV namespace. Nothing is sent to
 * Cloudflare, GitHub, or disk, and user text is never logged.
 *
 * Usage:
 *   node server/feedback-worker/dev/local-gateway.mjs
 *   PORT=8787 node server/feedback-worker/dev/local-gateway.mjs
 *
 * When FEEDBACK_EXPORT_TOKEN is not provided, a random token is printed once
 * for local export/ack calls. Never use these ephemeral local values in
 * production.
 */
import http from "node:http";
import { randomBytes } from "node:crypto";
import { handleRequest } from "../src/index.js";

const port = Number.parseInt(process.env.PORT ?? "8787", 10);
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  console.error("Invalid PORT");
  process.exit(2);
}

class MemoryKv {
  #store = new Map();

  async get(key) {
    return this.#store.has(key) ? this.#store.get(key) : null;
  }

  async put(key, value) {
    this.#store.set(key, String(value));
  }

  async delete(key) {
    this.#store.delete(key);
  }

  async list({ prefix = "", limit = 1000 } = {}) {
    const keys = [...this.#store.keys()]
      .filter((key) => key.startsWith(prefix))
      .sort()
      .slice(0, limit);
    return { keys: keys.map((name) => ({ name })), list_complete: true };
  }
}

const generatedToken = !process.env.FEEDBACK_EXPORT_TOKEN;
const exportToken = process.env.FEEDBACK_EXPORT_TOKEN || randomBytes(32).toString("hex");
const env = {
  FEEDBACK_AES_KEY: process.env.FEEDBACK_AES_KEY || randomBytes(32).toString("base64"),
  FEEDBACK_EXPORT_TOKEN: exportToken,
  FEEDBACK_KV: new MemoryKv(),
};

const MAX_LOCAL_BODY = 3 * 1024 * 1024;
const server = http.createServer(async (req, res) => {
  const chunks = [];
  let total = 0;
  for await (const chunk of req) {
    total += chunk.byteLength;
    if (total > MAX_LOCAL_BODY) {
      res.writeHead(413, { "Content-Type": "application/json; charset=utf-8" });
      res.end('{"ok":false,"error":"request_too_large"}');
      return;
    }
    chunks.push(chunk);
  }

  const headers = new Headers();
  for (const [name, value] of Object.entries(req.headers)) {
    if (value !== undefined) headers.set(name, Array.isArray(value) ? value.join(", ") : value);
  }
  const hasBody = req.method !== "GET" && req.method !== "HEAD" && total > 0;
  const request = new Request(`http://127.0.0.1:${port}${req.url ?? "/"}`, {
    method: req.method,
    headers,
    body: hasBody ? Buffer.concat(chunks) : undefined,
  });

  const response = await handleRequest(request, env);
  res.statusCode = response.status;
  for (const [name, value] of response.headers) res.setHeader(name, value);
  res.end(Buffer.from(await response.arrayBuffer()));

  // Log only routing metadata; never request/response bodies.
  console.log(`${req.method} ${new URL(request.url).pathname} -> ${response.status}`);
});

server.listen(port, "127.0.0.1", () => {
  console.log(`[local-gateway] http://127.0.0.1:${port}`);
  if (generatedToken) {
    console.log(`[local-gateway] ephemeral FEEDBACK_EXPORT_TOKEN=${exportToken}`);
  }
});
