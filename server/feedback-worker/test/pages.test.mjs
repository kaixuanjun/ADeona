import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import { decryptFeedback } from "../src/lib.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const KEY = Buffer.alloc(32, 0x5a).toString("base64");
const EXPORT_TOKEN = "export-token-for-pages-bundle-test-1234";

class FakeKv {
  constructor() {
    this.store = new Map();
    this.putCalls = [];
  }
  async put(key, value, options) {
    this.store.set(key, value);
    this.putCalls.push({ key, options });
  }
  async get(key) {
    return this.store.get(key) ?? null;
  }
  async delete(key) {
    this.store.delete(key);
  }
  async list({ prefix = "", limit = 1000 } = {}) {
    return {
      keys: [...this.store.keys()]
        .filter((key) => key.startsWith(prefix))
        .sort()
        .slice(0, limit)
        .map((name) => ({ name })),
    };
  }
}

test("Pages advanced-mode bundle exposes a working default.fetch handler", async () => {
  const output = execFileSync(process.execPath, ["build-pages.mjs"], {
    cwd: ROOT,
    encoding: "utf8",
  });
  assert.match(output, /Built Cloudflare Pages bundle/);

  const routes = JSON.parse(await readFile(path.join(ROOT, "dist", "_routes.json"), "utf8"));
  assert.deepEqual(routes, { version: 1, include: ["/*"], exclude: [] });
  const built = await import(`${pathToFileURL(path.join(ROOT, "dist", "_worker.js")).href}?t=${Date.now()}`);
  assert.equal(typeof built.default.fetch, "function");

  const health = await built.default.fetch(new Request("https://adeona-feedback.pages.dev/health"));
  assert.equal(health.status, 200);
  assert.equal((await health.json()).ok, true);

  const kv = new FakeKv();
  const env = {
    FEEDBACK_KV: kv,
    FEEDBACK_AES_KEY: KEY,
    FEEDBACK_EXPORT_TOKEN: EXPORT_TOKEN,
  };
  const line = {
    text: "这是一条页面模式测试漏拦记录",
    label: 1,
    source: "missed_ad",
    package: "com.example.fixture",
    secret_marker: "DO_NOT_STORE_PAGES_BUNDLE",
  };
  const upload = await built.default.fetch(
    new Request("https://adeona-feedback.pages.dev/v1/feedback", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        schema: "adeona-feedback-v1",
        consent: true,
        uploader: "  测试用户  ",
        clientVersion: "1.2.0",
        modelVersion: "5.0.0",
        document: `${JSON.stringify(line)}\n`,
        unexpected: "DO_NOT_STORE_PAGES_ENVELOPE",
      }),
    }),
    env,
  );
  assert.equal(upload.status, 200);
  const uploadBody = await upload.json();
  assert.equal(uploadBody.ok, true);
  assert.equal(uploadBody.accepted, 1);

  assert.equal(kv.putCalls.length, 1);
  const { key, options } = kv.putCalls[0];
  assert.match(key, /^inbox:2026\d{4}-\d{6}-[0-9a-f]{6}$/);
  assert.equal(options.expirationTtl, 90 * 24 * 60 * 60);

  const exported = await built.default.fetch(
    new Request("https://adeona-feedback.pages.dev/v1/export?limit=10", {
      headers: { authorization: `Bearer ${EXPORT_TOKEN}` },
    }),
    env,
  );
  assert.equal(exported.status, 200);
  const exportBody = await exported.json();
  assert.equal(exportBody.items.length, 1);
  assert.equal(exportBody.items[0].key, key);
  assert.deepEqual(Object.keys(exportBody.items[0].envelope).sort(), ["alg", "data", "id", "iv", "v"]);

  const plaintext = await decryptFeedback(
    exportBody.items[0].envelope,
    await crypto.subtle.importKey(
      "raw",
      Buffer.from(KEY, "base64"),
      { name: "AES-GCM" },
      false,
      ["decrypt"],
    ),
  );
  assert.equal(plaintext.uploader, "测试用户");
  assert.equal(plaintext.lines[0].package, "com.example.fixture");
  assert.equal(JSON.stringify(plaintext).includes("DO_NOT_STORE"), false);

  const ack = await built.default.fetch(
    new Request("https://adeona-feedback.pages.dev/v1/ack", {
      method: "POST",
      headers: {
        authorization: `Bearer ${EXPORT_TOKEN}`,
        "content-type": "application/json",
      },
      body: JSON.stringify({ keys: [key] }),
    }),
    env,
  );
  assert.equal(ack.status, 200);
  assert.equal(kv.store.size, 0);
});
