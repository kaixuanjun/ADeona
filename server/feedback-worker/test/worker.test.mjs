import test from "node:test";
import assert from "node:assert/strict";

import worker, { handleRequest } from "../src/index.js";
import {
  MAX_BODY_BYTES,
  MAX_LINES,
  decryptFeedback,
  importFeedbackKey,
  normalizeUploader,
} from "../src/lib.js";

const TEST_TOKEN = "export-token_TEST_DO_NOT_LEAK";
const TEST_KEY_B64 = Buffer.from(Uint8Array.from({ length: 32 }, (_, i) => i + 11)).toString("base64");
const NOW = new Date("2026-12-22T11:00:00.000Z");
const NOW_ISO = NOW.toISOString();
const FIRST_ID = "20261222-110000-000001";

class FakeKv {
  constructor(entries = {}) {
    this.store = new Map(Object.entries(entries));
    this.putCalls = [];
    this.listCalls = [];
    this.deleteCalls = [];
    this.getCalls = [];
  }
  async get(key) {
    this.getCalls.push(key);
    return this.store.has(key) ? this.store.get(key) : null;
  }
  async put(key, value, options) {
    this.putCalls.push({ key, value, options });
    this.store.set(key, value);
  }
  async delete(key) {
    this.deleteCalls.push(key);
    this.store.delete(key);
  }
  async list({ prefix = "", limit = 1000 } = {}) {
    this.listCalls.push({ prefix, limit });
    const keys = [...this.store.keys()]
      .filter((key) => key.startsWith(prefix))
      .sort()
      .slice(0, limit);
    return { keys: keys.map((name) => ({ name })), list_complete: true };
  }
}

function makeEnv(kv = new FakeKv(), overrides = {}) {
  return {
    FEEDBACK_KV: kv,
    FEEDBACK_AES_KEY: TEST_KEY_B64,
    FEEDBACK_EXPORT_TOKEN: TEST_TOKEN,
    ...overrides,
  };
}

function validLine(overrides = {}) {
  return { text: "这是一条漏拦广告", label: 1, source: "missed_ad", ...overrides };
}

function validPayload(overrides = {}) {
  return {
    schema: "adeona-feedback-v1",
    consent: true,
    uploader: "  测试用户\u0000 ",
    clientVersion: "1.2.0",
    modelVersion: "2026.12.1",
    document: `${JSON.stringify(validLine())}\n`,
    ...overrides,
  };
}

function makeRequest(body, {
  path = "/v1/feedback",
  method = "POST",
  raw = false,
  headers = {},
} = {}) {
  const init = { method, headers: { "content-type": "application/json", ...headers } };
  if (method !== "GET" && method !== "HEAD" && body !== undefined) {
    init.body = raw ? body : JSON.stringify(body);
  }
  return new Request(`https://feedback.adeona.test${path}`, init);
}

/** Deterministic random source: id random bytes 000001, ... and fixed 12-byte IV. */
function deterministicRandom() {
  let counter = 0;
  return (length) => {
    if (length === 3) return Uint8Array.of(0, 0, ++counter);
    if (length === 12) return Uint8Array.from({ length: 12 }, (_, i) => 0x30 + i);
    throw new Error(`unexpected random byte request: ${length}`);
  };
}

async function assertErrorResponse(response, status, code) {
  assert.equal(response.status, status);
  assert.equal(response.headers.get("content-type"), "application/json; charset=utf-8");
  assert.equal(response.headers.get("cache-control"), "no-store");
  const body = await response.json();
  assert.deepEqual(body, { ok: false, error: code });
  return body;
}

function storedEnvelope(kv, key = null) {
  if (key !== null) return JSON.parse(kv.store.get(key));
  const values = [...kv.store.values()];
  assert.equal(values.length, 1);
  return JSON.parse(values[0]);
}

test("POST /v1/feedback: valid batch is validated, encrypted and stored in KV", async () => {
  const line1 = {
    text: "需要拦截的广告文本🚫",
    label: 1,
    source: "missed_ad",
    app: "微信",
    package: "com.tencent.mm",
    score: 0.93,
    timestamp: 1790000000000,
    model_version: "2026.12.1",
    notification_id: 77,
  };
  const line2 = { text: "第二条", label: 1, source: "missed_ad" };
  const payload = validPayload({
    document: `${JSON.stringify({ ...line1, title: "DO_NOT_STORE", deviceId: "DO_NOT_STORE" })}\r\n${JSON.stringify({ ...line2, prompt: "DO_NOT_STORE" })}\n\n`,
    extraTopLevel: "DO_NOT_STORE",
  });
  const kv = new FakeKv();
  let randomCalls = 0;
  const baseRandom = deterministicRandom();
  const response = await handleRequest(makeRequest(payload), makeEnv(kv), {
    now: NOW,
    randomBytes: (length) => {
      randomCalls += 1;
      return baseRandom(length);
    },
  });

  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "application/json; charset=utf-8");
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.deepEqual(await response.json(), { ok: true, id: FIRST_ID, accepted: 2 });
  assert.equal(randomCalls, 2, "one 3-byte id draw and one 12-byte IV draw");
  assert.equal(kv.putCalls.length, 1);
  const call = kv.putCalls[0];
  assert.equal(call.key, `inbox:${FIRST_ID}`);
  assert.deepEqual(call.options, { expirationTtl: 90 * 24 * 60 * 60 });

  const envelope = JSON.parse(call.value);
  assert.deepEqual(Object.keys(envelope), ["v", "id", "alg", "iv", "data"]);
  assert.equal(call.value.includes("需要拦截"), false, "user text is not stored in plaintext");
  assert.equal(call.value.includes("DO_NOT_STORE"), false);
  assert.equal(envelope.v, 1);
  assert.equal(envelope.id, FIRST_ID);
  assert.equal(envelope.alg, "A256GCM");
  assert.equal(Buffer.from(envelope.iv, "base64").byteLength, 12);
  assert.ok(Buffer.from(envelope.data, "base64").byteLength > 16);

  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = await decryptFeedback(envelope, key);
  assert.deepEqual(Object.keys(plaintext), [
    "schema", "uploader", "clientVersion", "modelVersion", "receivedAt", "lines",
  ]);
  assert.deepEqual(plaintext, {
    schema: "adeona-feedback-v1",
    uploader: "测试用户",
    clientVersion: "1.2.0",
    modelVersion: "2026.12.1",
    receivedAt: NOW_ISO,
    lines: [line1, line2],
  });
  assert.equal(JSON.stringify(plaintext).includes("DO_NOT_STORE"), false);
});

test("POST /v1/feedback: mixed missed_ad and feedback lines survive encryption, KV and export", async () => {
  const lines = [
    validLine({ text: "漏拦广告" }),
    { text: "误拦正常通知", label: 0, source: "feedback", app: "微信" },
    { text: "准确拦截广告", label: 1, source: "feedback" },
  ];
  const payload = validPayload({
    document: `${lines.map((line) => JSON.stringify(line)).join("\n")}\n`,
  });
  const kv = new FakeKv();
  const response = await handleRequest(makeRequest(payload), makeEnv(kv), {
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true, id: FIRST_ID, accepted: 3 });

  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = await decryptFeedback(storedEnvelope(kv), key);
  assert.deepEqual(plaintext.lines, lines);

  const exported = await handleRequest(makeRequest(undefined, {
    method: "GET",
    path: "/v1/export?limit=10",
    headers: { authorization: `Bearer ${TEST_TOKEN}` },
  }), makeEnv(kv));
  assert.equal(exported.status, 200);
  const body = await exported.json();
  assert.equal(body.items.length, 1);
  assert.equal(body.items[0].key, `inbox:${FIRST_ID}`);
  const exportedPlaintext = await decryptFeedback(body.items[0].envelope, key);
  assert.deepEqual(exportedPlaintext.lines, lines);
  assert.deepEqual(kv.deleteCalls, [], "export must not delete acknowledged keys");
});

test("POST /v1/feedback: blank uploader -> 匿名 and minimal fields are accepted", async () => {
  const payload = {
    schema: "adeona-feedback-v1",
    consent: true,
    uploader: " \u0000\t ",
    document: JSON.stringify({ text: "广告", label: 1, source: "missed_ad" }),
  };
  const kv = new FakeKv();
  const response = await handleRequest(makeRequest(payload), makeEnv(kv), {
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true, id: FIRST_ID, accepted: 1 });
  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = await decryptFeedback(storedEnvelope(kv), key);
  assert.deepEqual(plaintext, {
    schema: "adeona-feedback-v1",
    uploader: "匿名",
    clientVersion: "",
    modelVersion: "",
    receivedAt: NOW_ISO,
    lines: [{ text: "广告", label: 1, source: "missed_ad" }],
  });
});

test("POST /v1/feedback: uploader handling through the HTTP path", async () => {
  const inputs = [
    undefined,
    "",
    "   ",
    "\u0000\u202E ",
    "  Alice  ",
    "a\u0000b\u202Ec",
    "a".repeat(40),
    "🙂".repeat(40),
    "A\u200DB",
    `${"a".repeat(31)} b`,
  ];
  for (const uploader of inputs) {
    const payload = validPayload({ uploader, document: `${JSON.stringify(validLine())}\n` });
    if (uploader === undefined) delete payload.uploader;
    const kv = new FakeKv();
    const response = await handleRequest(makeRequest(payload), makeEnv(kv), {
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    assert.equal(response.status, 200);
    const key = await importFeedbackKey(TEST_KEY_B64);
    const plaintext = await decryptFeedback(storedEnvelope(kv), key);
    assert.equal(plaintext.uploader, normalizeUploader(uploader));
  }
});

test("POST /v1/feedback: invalid, mixed and oversized documents reject before touching KV", async () => {
  const doc = (...lines) => lines.map((line) => JSON.stringify(line)).join("\n");
  const longText = "a".repeat(4001);
  const lines2001 = Array.from(
    { length: MAX_LINES + 1 },
    (_, i) => JSON.stringify(validLine({ text: `line ${i}` })),
  ).join("\n");
  const cases = [
    { code: "schema_mismatch", payload: validPayload({ schema: "adeona-feedback-v2" }) },
    { code: "consent_required", payload: validPayload({ consent: false }) },
    { code: "consent_required", payload: validPayload({ consent: "true" }) },
    { code: "consent_required", payload: (() => { const p = validPayload(); delete p.consent; return p; })() },
    { code: "invalid_uploader", payload: validPayload({ uploader: 42 }) },
    { code: "invalid_clientVersion", payload: validPayload({ clientVersion: 1 }) },
    { code: "invalid_modelVersion", payload: validPayload({ modelVersion: null }) },
    { code: "invalid_document", payload: validPayload({ document: null }) },
    { code: "empty_document", payload: validPayload({ document: " \n\n" }) },
    { code: "invalid_line_json", payload: validPayload({ document: `${JSON.stringify(validLine())}\n{broken` }) },
    { code: "invalid_line_blank", payload: validPayload({ document: `${JSON.stringify(validLine())}\n\n${JSON.stringify(validLine())}` }) },
    { code: "invalid_source", payload: validPayload({ document: doc(validLine(), { text: "未知来源", label: 1, source: "ads" }) }) },
    { code: "invalid_label", payload: validPayload({ document: doc(validLine(), { text: "漏拦负标签", label: 0, source: "missed_ad" }) }) },
    { code: "invalid_label", payload: validPayload({ document: doc(validLine(), { text: "误拦标签 2", label: 2, source: "feedback" }) }) },
    { code: "invalid_label", payload: validPayload({ document: doc(validLine(), { text: "误拦布尔标签", label: true, source: "feedback" }) }) },
    { code: "invalid_label", payload: validPayload({ document: doc(validLine(), { text: "误拦浮点标签", label: 0.5, source: "feedback" }) }) },
    { code: "invalid_label", payload: validPayload({ document: doc(validLine(), { text: "误拦字符串标签", label: "0", source: "feedback" }) }) },
    { code: "invalid_text", payload: validPayload({ document: doc(validLine(), { text: "   ", label: 1, source: "missed_ad" }) }) },
    { code: "text_too_long", payload: validPayload({ document: doc(validLine({ text: longText })) }) },
    { code: "too_many_lines", payload: validPayload({ document: lines2001 }) },
  ];

  const kv = new FakeKv();
  for (const { code, payload } of cases) {
    // Even without any Worker secrets, validation runs first and returns 400.
    const response = await handleRequest(makeRequest(payload), {}, {
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    await assertErrorResponse(response, 400, code);
  }
  for (const raw of ["null", "[]", '"string"', "42"]) {
    const response = await handleRequest(makeRequest(raw, { raw: true }), makeEnv(kv), {
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    await assertErrorResponse(response, 400, "invalid_payload");
  }
  assert.equal(kv.putCalls.length, 0);
  assert.equal(kv.store.size, 0);
});

test("POST /v1/feedback: malformed JSON/UTF-8 and bodies over 2 MiB -> 400/413 before KV", async () => {
  const kv = new FakeKv();
  let response = await handleRequest(makeRequest("{broken", { raw: true }), makeEnv(kv), { now: NOW });
  await assertErrorResponse(response, 400, "invalid_json");

  response = await handleRequest(makeRequest("", { raw: true }), makeEnv(kv), { now: NOW });
  await assertErrorResponse(response, 400, "invalid_json");

  response = await handleRequest(
    makeRequest(new Uint8Array([0xff, 0xfe, 0xfd]), { raw: true }),
    makeEnv(kv),
    { now: NOW },
  );
  await assertErrorResponse(response, 400, "invalid_utf8");

  const oversized = JSON.stringify({ ...validPayload(), document: "a".repeat(MAX_BODY_BYTES) });
  assert.ok(Buffer.byteLength(oversized) > MAX_BODY_BYTES);
  response = await handleRequest(makeRequest(oversized, { raw: true }), makeEnv(kv), { now: NOW });
  await assertErrorResponse(response, 413, "request_too_large");
  assert.equal(kv.putCalls.length, 0);
});

test("POST /v1/feedback: missing/invalid KV binding or AES key -> 500 server_misconfigured without leaks", async () => {
  const badEnvs = [
    { ...makeEnv(), FEEDBACK_AES_KEY: undefined },
    { ...makeEnv(), FEEDBACK_AES_KEY: "" },
    { ...makeEnv(), FEEDBACK_AES_KEY: "not-base64!!" },
    { ...makeEnv(), FEEDBACK_AES_KEY: Buffer.alloc(16).toString("base64") },
    { ...makeEnv(), FEEDBACK_AES_KEY: Buffer.alloc(33).toString("base64") },
    { ...makeEnv(), FEEDBACK_KV: undefined },
    { ...makeEnv(), FEEDBACK_KV: {} },
    { ...makeEnv(), FEEDBACK_KV: { get() {}, put() {}, delete() {} } },
  ];
  for (const env of badEnvs) {
    const response = await handleRequest(makeRequest(validPayload()), env, {
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    const body = await assertErrorResponse(response, 500, "server_misconfigured");
    const text = JSON.stringify(body);
    assert.equal(text.includes(TEST_TOKEN), false);
    assert.equal(text.includes(TEST_KEY_B64), false);
    assert.equal(text.includes("这是一条漏拦广告"), false);
  }
});

test("POST /v1/feedback: KV put failure -> 500 storage_error without retry or leak", async () => {
  const kv = new FakeKv();
  kv.put = async () => {
    throw new Error("KV exploded DO_NOT_LEAK");
  };
  const response = await handleRequest(makeRequest(validPayload()), makeEnv(kv), {
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  const body = await assertErrorResponse(response, 500, "storage_error");
  const text = JSON.stringify(body);
  assert.equal(text.includes("DO_NOT_LEAK"), false);
  assert.equal(text.includes(TEST_TOKEN), false);
  assert.equal(text.includes("这是一条漏拦广告"), false);
});

test("POST /v1/feedback: 2000 valid lines are accepted and stored", async () => {
  const lines = Array.from({ length: MAX_LINES }, (_, i) => JSON.stringify(validLine({ text: `广告 ${i}` })));
  const payload = validPayload({ document: lines.join("\n") });
  assert.ok(Buffer.byteLength(payload.document) < MAX_BODY_BYTES);
  const kv = new FakeKv();
  const response = await handleRequest(makeRequest(payload), makeEnv(kv), {
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true, id: FIRST_ID, accepted: MAX_LINES });
  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = await decryptFeedback(storedEnvelope(kv), key);
  assert.equal(plaintext.lines.length, MAX_LINES);
  assert.equal(plaintext.lines[1999].text, "广告 1999");
});

test("GET /v1/export: bearer auth, limit validation, sorted items and no deletes", async () => {
  const kv = new FakeKv();
  const env = makeEnv(kv);
  // Two feedback uploads produce two sorted ids (000001, 000002) in KV.
  const randomBytes = deterministicRandom();
  for (const text of ["第一条", "第二条"]) {
    const response = await handleRequest(
      makeRequest(validPayload({ document: JSON.stringify(validLine({ text })) })),
      env,
      { now: NOW, randomBytes },
    );
    assert.equal(response.status, 200);
  }
  assert.equal(kv.putCalls.length, 2);

  let response = await handleRequest(makeRequest(undefined, { method: "GET", path: "/v1/export" }), env);
  await assertErrorResponse(response, 401, "unauthorized");
  assert.equal(response.headers.get("www-authenticate"), "Bearer");
  assert.equal(kv.listCalls.length, 0);

  response = await handleRequest(makeRequest(undefined, {
    method: "GET", path: "/v1/export", headers: { authorization: "Bearer wrong-token" },
  }), env);
  await assertErrorResponse(response, 401, "unauthorized");
  assert.equal(kv.listCalls.length, 0);

  response = await handleRequest(makeRequest(undefined, {
    method: "GET", path: "/v1/export", headers: { authorization: `Basic ${TEST_TOKEN}` },
  }), env);
  await assertErrorResponse(response, 401, "unauthorized");

  for (const limit of ["0", "501", "abc", "1.5", ""]) {
    response = await handleRequest(makeRequest(undefined, {
      method: "GET",
      path: `/v1/export?limit=${encodeURIComponent(limit)}`,
      headers: { authorization: `Bearer ${TEST_TOKEN}` },
    }), env);
    const code = limit === "" ? "invalid_limit" : "invalid_limit";
    await assertErrorResponse(response, 400, code);
  }

  response = await handleRequest(makeRequest(undefined, {
    method: "GET", path: "/v1/export?limit=1", headers: { authorization: `Bearer ${TEST_TOKEN}` },
  }), env);
  assert.equal(response.status, 200);
  const limited = await response.json();
  assert.deepEqual(Object.keys(limited), ["items"]);
  assert.equal(limited.items.length, 1);
  assert.equal(limited.items[0].key, "inbox:20261222-110000-000001");
  assert.equal(limited.items[0].envelope.id, "20261222-110000-000001");
  assert.deepEqual(kv.listCalls.at(-1), { prefix: "inbox:", limit: 1 });
  assert.deepEqual(kv.deleteCalls, [], "export must never acknowledge/delete");

  response = await handleRequest(makeRequest(undefined, {
    method: "GET", path: "/v1/export?limit=2", headers: { authorization: `Bearer ${TEST_TOKEN}` },
  }), env);
  const all = await response.json();
  assert.equal(all.items.length, 2);
  assert.deepEqual(all.items.map((item) => item.key), [
    "inbox:20261222-110000-000001",
    "inbox:20261222-110000-000002",
  ]);
  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = await decryptFeedback(all.items[0].envelope, key);
  assert.equal(plaintext.lines[0].text, "第一条");

  const missingTokenEnv = makeEnv(kv, { FEEDBACK_EXPORT_TOKEN: "" });
  response = await handleRequest(makeRequest(undefined, {
    method: "GET", path: "/v1/export", headers: { authorization: `Bearer ${TEST_TOKEN}` },
  }), missingTokenEnv);
  await assertErrorResponse(response, 500, "server_misconfigured");
});

test("GET /v1/export: corrupt/missing KV values are skipped while valid entries are returned", async () => {
  const kv = new FakeKv({
    "inbox:20261222-110000-aaaaaa": "{not json",
    "inbox:20261222-110001-bbbbbb": "null",
    "inbox:20261222-110002-cccccc": "[]",
    "outbox:20261222-110003-dddddd": JSON.stringify({ v: 1, id: "x", alg: "A256GCM", iv: "AA==", data: "AA==" }),
  });
  kv.get = async (key) => (key.endsWith("dddddd") ? null : kv.store.get(key));
  const response = await handleRequest(makeRequest(undefined, {
    method: "GET", path: "/v1/export", headers: { authorization: `Bearer ${TEST_TOKEN}` },
  }), makeEnv(kv));
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { items: [] });
});

test("POST /v1/ack: deletes only requested keys, dedupes, and is idempotent", async () => {
  const kv = new FakeKv();
  const env = makeEnv(kv);
  const randomBytes = deterministicRandom();
  for (const text of ["第一条", "第二条", "第三条"]) {
    const response = await handleRequest(
      makeRequest(validPayload({ document: JSON.stringify(validLine({ text })) })),
      env,
      { now: NOW, randomBytes },
    );
    assert.equal(response.status, 200);
  }
  const ids = [...kv.store.keys()].map((key) => key.slice("inbox:".length)).sort();
  assert.deepEqual(ids, [
    "20261222-110000-000001",
    "20261222-110000-000002",
    "20261222-110000-000003",
  ]);

  let response = await handleRequest(makeRequest({
    keys: [`inbox:${ids[0]}`, `inbox:${ids[0]}`, `inbox:${ids[1]}`],
  }, { path: "/v1/ack", headers: { authorization: `Bearer ${TEST_TOKEN}` } }), env);
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true, deleted: 2 });
  assert.deepEqual(kv.deleteCalls, [`inbox:${ids[0]}`, `inbox:${ids[1]}`]);
  assert.deepEqual([...kv.store.keys()], [`inbox:${ids[2]}`]);

  response = await handleRequest(makeRequest({
    keys: [`inbox:${ids[0]}`, `inbox:${ids[2]}`],
  }, { path: "/v1/ack", headers: { authorization: `Bearer ${TEST_TOKEN}` } }), env);
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true, deleted: 2 });
  assert.equal(kv.store.size, 0);
  assert.deepEqual(kv.deleteCalls.slice(2), [`inbox:${ids[0]}`, `inbox:${ids[2]}`]);

  response = await handleRequest(makeRequest({ keys: [] }, {
    path: "/v1/ack", headers: { authorization: `Bearer ${TEST_TOKEN}` },
  }), env);
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true, deleted: 0 });
});

test("POST /v1/ack: auth, body validation and KV failures", async () => {
  const kv = new FakeKv({ [`inbox:${FIRST_ID}`]: "envelope" });
  const env = makeEnv(kv);

  let response = await handleRequest(makeRequest({ keys: [`inbox:${FIRST_ID}`] }, { path: "/v1/ack" }), env);
  await assertErrorResponse(response, 401, "unauthorized");
  assert.equal(kv.deleteCalls.length, 0);

  response = await handleRequest(makeRequest({ keys: [`inbox:${FIRST_ID}`] }, {
    path: "/v1/ack", headers: { authorization: "Bearer wrong-token" },
  }), env);
  await assertErrorResponse(response, 401, "unauthorized");
  assert.equal(kv.deleteCalls.length, 0);

  for (const [body, code] of [
    [{}, "invalid_ack_body"],
    [{ keys: "not-array" }, "invalid_ack_body"],
    [[], "invalid_ack_body"],
    [{ keys: [FIRST_ID] }, "invalid_ack_key"],
    [{ keys: [`outbox:${FIRST_ID}`] }, "invalid_ack_key"],
    [{ keys: ["inbox:bad"] }, "invalid_ack_key"],
    [{ keys: [1] }, "invalid_ack_keys"],
    [{ keys: Array(501).fill(`inbox:${FIRST_ID}`) }, "invalid_ack_keys"],
  ]) {
    response = await handleRequest(makeRequest(body, {
      path: "/v1/ack", headers: { authorization: `Bearer ${TEST_TOKEN}` },
    }), env);
    await assertErrorResponse(response, 400, code);
  }
  assert.equal(kv.deleteCalls.length, 0);

  response = await handleRequest(makeRequest("{broken", {
    path: "/v1/ack", headers: { authorization: `Bearer ${TEST_TOKEN}` }, raw: true,
  }), env);
  await assertErrorResponse(response, 400, "invalid_json");

  kv.delete = async () => {
    throw new Error("KV delete exploded DO_NOT_LEAK");
  };
  response = await handleRequest(makeRequest({ keys: [`inbox:${FIRST_ID}`] }, {
    path: "/v1/ack", headers: { authorization: `Bearer ${TEST_TOKEN}` },
  }), env);
  const errorBody = await assertErrorResponse(response, 500, "storage_error");
  assert.equal(JSON.stringify(errorBody).includes("DO_NOT_LEAK"), false);
});

test("GET /health and routing: health without secrets, 404/405 with Allow headers", async () => {
  assert.equal(typeof worker.fetch, "function");
  let response = await handleRequest(makeRequest(undefined, { method: "GET", path: "/health" }), {});
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "application/json; charset=utf-8");
  assert.deepEqual(await response.json(), { ok: true });

  response = await handleRequest(makeRequest(undefined, { method: "GET", path: "/health?probe=1" }), {});
  assert.equal(response.status, 200);

  response = await handleRequest(makeRequest(validPayload(), { path: "/health" }), {});
  assert.equal(response.status, 405);
  assert.equal(response.headers.get("allow"), "GET");
  assert.deepEqual(await response.json(), { ok: false, error: "method_not_allowed" });

  response = await handleRequest(makeRequest(undefined, { method: "DELETE", path: "/health" }), {});
  assert.equal(response.status, 405);
  assert.equal(response.headers.get("allow"), "GET");

  response = await handleRequest(makeRequest(undefined, { method: "GET", path: "/v1/feedback" }), {});
  assert.equal(response.status, 405);
  assert.equal(response.headers.get("allow"), "POST");

  response = await handleRequest(makeRequest(undefined, { method: "POST", path: "/v1/export" }), {});
  assert.equal(response.status, 405);
  assert.equal(response.headers.get("allow"), "GET");

  response = await handleRequest(makeRequest(undefined, { method: "GET", path: "/v1/ack" }), {});
  assert.equal(response.status, 405);
  assert.equal(response.headers.get("allow"), "POST");

  for (const path of ["/", "/v1", "/v1/feedback/", "/v2/feedback", "/v1/export/", "/v1/ack/", "/unknown"]) {
    response = await handleRequest(makeRequest(undefined, { method: "GET", path }), {});
    await assertErrorResponse(response, 404, "not_found");
  }
});

test("request handling never writes user text, tokens, keys or upstream bodies to the console", async () => {
  const original = {};
  const logged = [];
  for (const method of ["log", "info", "warn", "error", "debug"]) {
    original[method] = console[method];
    console[method] = (...args) => logged.push({ method, args });
  }
  try {
    const kv = new FakeKv();
    const env = makeEnv(kv);
    let response = await handleRequest(makeRequest(validPayload()), env, {
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    assert.equal(response.status, 200);

    response = await handleRequest(
      makeRequest(validPayload({ document: JSON.stringify({ text: "PRIVATE_USER_TEXT", label: 1, source: "ads" }) })),
      env,
      { now: NOW, randomBytes: deterministicRandom() },
    );
    assert.equal(response.status, 400);

    response = await handleRequest(makeRequest(undefined, {
      method: "GET", path: "/v1/export", headers: { authorization: `Bearer ${TEST_TOKEN}` },
    }), env);
    assert.equal(response.status, 200);

    response = await handleRequest(makeRequest({ keys: [`inbox:${FIRST_ID}`] }, {
      path: "/v1/ack", headers: { authorization: `Bearer ${TEST_TOKEN}` },
    }), env);
    assert.equal(response.status, 200);

    kv.put = async () => {
      throw new Error(`PUT exploded ${TEST_TOKEN} PRIVATE_USER_TEXT`);
    };
    response = await handleRequest(makeRequest(validPayload({ uploader: "PRIVATE_UPLOADER" })), env, {
      now: NOW, randomBytes: deterministicRandom(),
    });
    assert.equal(response.status, 500);
  } finally {
    for (const method of Object.keys(original)) console[method] = original[method];
  }
  assert.equal(logged.length, 0);
});

test("update manifest proxy is allowlisted, uncached and falls back", async () => {
  const calls = [];
  let rawStatus = 200;
  const fetchImpl = async (target, init) => {
    calls.push({ target, init });
    if (target.startsWith("https://raw.githubusercontent.com/")) {
      if (rawStatus !== 200) return new Response("nope", { status: rawStatus });
      return new Response('{"version":"5.1.0"}', { status: 200 });
    }
    return new Response('{"version":"from-jsdelivr"}', { status: 200 });
  };
  const deps = { fetchImpl };

  let response = await handleRequest(
    makeRequest(undefined, { method: "GET", path: "/update/model.json" }), makeEnv(), deps,
  );
  assert.equal(response.status, 200);
  assert.equal(await response.text(), '{"version":"5.1.0"}');
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.match(calls[0].target, /^https:\/\/raw\.githubusercontent\.com\/kaixuanjun\/ADeona\/main\/update\/model\.json\?t=\d+$/);

  calls.length = 0;
  response = await handleRequest(
    makeRequest(undefined, { method: "GET", path: "/update/not-allowed.json" }), makeEnv(), deps,
  );
  assert.equal(response.status, 404);
  assert.equal(calls.length, 0);

  response = await handleRequest(
    makeRequest(undefined, { method: "POST", path: "/update/config.json" }), makeEnv(), deps,
  );
  assert.equal(response.status, 405);

  rawStatus = 503;
  response = await handleRequest(
    makeRequest(undefined, { method: "GET", path: "/update/client.json" }), makeEnv(), deps,
  );
  assert.equal(response.status, 200);
  assert.equal(await response.text(), '{"version":"from-jsdelivr"}');

  const badDeps = { fetchImpl: async () => new Response("not json", { status: 200 }) };
  response = await handleRequest(
    makeRequest(undefined, { method: "GET", path: "/update/client.json" }), makeEnv(), badDeps,
  );
  assert.equal(response.status, 502);
});

test("update asset proxy serves allowlisted model and client files from GitHub release", async () => {
  const calls = [];
  const fetchImpl = async (target, init) => {
    calls.push({ target, init });
    if (target.includes("/model-v5.3.3/ad_classifier.onnx")) {
      return new Response("ONNX_BYTES", { status: 200 });
    }
    if (target.includes("/client-v1.4.0/ADeona-v1.4.0.apk")) {
      return new Response("APK_BYTES", { status: 200 });
    }
    return new Response("missing", { status: 404 });
  };
  const deps = { fetchImpl };

  let response = await handleRequest(
    makeRequest(undefined, { method: "GET", path: "/update/assets/model-v5.3.3/ad_classifier.onnx" }),
    makeEnv(), deps,
  );
  assert.equal(response.status, 200);
  assert.equal(await response.text(), "ONNX_BYTES");
  assert.equal(response.headers.get("content-type"), "application/octet-stream");
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(
    calls[0].target,
    "https://github.com/kaixuanjun/ADeona/releases/download/model-v5.3.3/ad_classifier.onnx",
  );

  response = await handleRequest(
    makeRequest(undefined, { method: "GET", path: "/update/assets/client-v1.4.0/ADeona-v1.4.0.apk" }),
    makeEnv(), deps,
  );
  assert.equal(response.status, 200);
  assert.equal(await response.text(), "APK_BYTES");
  assert.equal(response.headers.get("content-type"), "application/vnd.android.package-archive");

  const before = calls.length;
  for (const path of [
    "/update/assets/model-v5.3.3/evil.bin",
    "/update/assets/model-v9/../secret",
    "/update/assets/model-v5.3.3/token",
    "/update/assets/client-v1.4.0/ADeona-v9.9.9.apk",
  ]) {
    response = await handleRequest(makeRequest(undefined, { method: "GET", path }), makeEnv(), deps);
    assert.equal(response.status, 404, path);
  }
  assert.equal(calls.length, before);

  response = await handleRequest(
    makeRequest(undefined, { method: "GET", path: "/update/assets/model-v5.3.3/vocab.json" }),
    makeEnv(), { fetchImpl: async () => new Response("nope", { status: 503 }) },
  );
  assert.equal(response.status, 502);
  assert.equal(await response.text(), '{"ok":false,"error":"upstream_unavailable"}');
});
