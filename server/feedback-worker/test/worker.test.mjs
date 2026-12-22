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

const TEST_TOKEN = "github_pat_TEST_TOKEN_DO_NOT_LEAK";
const TEST_KEY_B64 = Buffer.from(Uint8Array.from({ length: 32 }, (_, i) => i + 11)).toString("base64");
const ENV = Object.freeze({
  GITHUB_TOKEN: TEST_TOKEN,
  FEEDBACK_AES_KEY: TEST_KEY_B64,
  FEEDBACK_REPO: "kaixuanjun/ADeona",
  FEEDBACK_BRANCH: "main",
});
const NOW = new Date("2026-12-22T11:00:00.000Z");
const NOW_ISO = NOW.toISOString();
const FIRST_ID = "20261222-110000-000001";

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

function makeRequest(body, { path = "/v1/feedback", method = "POST", raw = false, headers = {} } = {}) {
  const init = { method, headers: { "content-type": "application/json", ...headers } };
  if (method !== "GET" && method !== "HEAD" && body !== undefined) {
    init.body = raw ? body : JSON.stringify(body);
  }
  return new Request(`https://feedback.adeona.test${path}`, init);
}

/** Deterministic random source: id random bytes 000001, 000002, ... and fixed 12-byte IV. */
function deterministicRandom() {
  let counter = 0;
  return (length) => {
    if (length === 3) return Uint8Array.of(0, 0, ++counter);
    if (length === 12) return Uint8Array.from({ length: 12 }, (_, i) => 0x30 + i);
    throw new Error(`unexpected random byte request: ${length}`);
  };
}

/** Mock GitHub fetch; records every call. responses entries: {status, body, throw} */
function mockFetch(calls, responses = []) {
  let index = 0;
  return async (url, init) => {
    calls.push({ url: String(url), init });
    const next = responses[index] ?? { status: 201, body: { content: { path: "feedback" } } };
    index += 1;
    if (next.throw) throw new Error(next.message ?? "network failure DO_NOT_LEAK");
    const body = next.body === undefined ? {} : next.body;
    return new Response(typeof body === "string" ? body : JSON.stringify(body), {
      status: next.status ?? 201,
      headers: { "content-type": "application/json" },
    });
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

function decodeGitHubBody(init) {
  const body = JSON.parse(init.body);
  const fileText = Buffer.from(body.content, "base64").toString("utf8");
  return { body, fileText, envelope: JSON.parse(fileText) };
}

test("POST /v1/feedback: valid mixed-length batch is validated, encrypted and PUT to the inbox", async () => {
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

  const calls = [];
  const fetchImpl = mockFetch(calls);
  let randomCalls = 0;
  const baseRandom = deterministicRandom();
  const randomBytes = (length) => {
    randomCalls += 1;
    return baseRandom(length);
  };

  const response = await handleRequest(makeRequest(payload), ENV, { fetchImpl, now: NOW, randomBytes });
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "application/json; charset=utf-8");
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.deepEqual(await response.json(), { ok: true, id: FIRST_ID, accepted: 2 });
  assert.equal(randomCalls, 2, "one 3-byte id draw and one 12-byte IV draw");

  assert.equal(calls.length, 1);
  const { url, init } = calls[0];
  assert.equal(
    url,
    `https://api.github.com/repos/kaixuanjun/ADeona/contents/feedback/inbox/2026/${FIRST_ID}.json`,
  );
  assert.equal(init.method, "PUT");
  assert.equal(init.headers.Authorization, `Bearer ${TEST_TOKEN}`);
  assert.equal(init.headers.Accept, "application/vnd.github+json");
  assert.equal(init.headers["Content-Type"], "application/json; charset=utf-8");
  assert.equal(init.headers["X-GitHub-Api-Version"], "2022-11-28");

  const { body: githubBody, fileText, envelope } = decodeGitHubBody(init);
  assert.deepEqual(Object.keys(githubBody).sort(), ["branch", "content", "message"]);
  assert.equal(githubBody.branch, "main");
  assert.equal(githubBody.message, `feedback: ${FIRST_ID}`);
  assert.equal("sha" in githubBody, false, "new inbox files are created without sha");
  assert.equal(fileText.includes("需要拦截"), false, "user text is not stored in plaintext");
  assert.equal(fileText.includes("DO_NOT_STORE"), false);
  assert.deepEqual(Object.keys(envelope), ["v", "id", "alg", "iv", "data"]);
  assert.equal(envelope.v, 1);
  assert.equal(envelope.id, FIRST_ID);
  assert.equal(envelope.alg, "A256GCM");
  assert.equal(Buffer.from(envelope.iv, "base64").byteLength, 12);
  assert.ok(Buffer.from(envelope.data, "base64").byteLength > 16);

  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = await decryptFeedback(envelope, key);
  assert.deepEqual(Object.keys(plaintext), ["schema", "uploader", "clientVersion", "modelVersion", "receivedAt", "lines"]);
  assert.deepEqual(plaintext, {
    schema: "adeona-feedback-v1",
    uploader: "测试用户",
    clientVersion: "1.2.0",
    modelVersion: "2026.12.1",
    receivedAt: NOW_ISO,
    lines: [line1, line2],
  });
  assert.equal(plaintext.lines.length, 2);
  assert.equal(JSON.stringify(plaintext).includes("DO_NOT_STORE"), false);
  assert.equal(JSON.stringify(plaintext).includes("extraTopLevel"), false);
});

test("POST /v1/feedback: defaults repo/branch, blank uploader -> 匿名, minimal fields", async () => {
  const payload = {
    schema: "adeona-feedback-v1",
    consent: true,
    uploader: " \u0000\t ",
    document: JSON.stringify({ text: "广告", label: 1, source: "missed_ad" }),
  };
  const calls = [];
  const response = await handleRequest(makeRequest(payload), {
    GITHUB_TOKEN: TEST_TOKEN,
    FEEDBACK_AES_KEY: TEST_KEY_B64,
  }, { fetchImpl: mockFetch(calls), now: NOW, randomBytes: deterministicRandom() });

  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true, id: FIRST_ID, accepted: 1 });
  assert.equal(calls.length, 1);
  assert.equal(
    calls[0].url,
    `https://api.github.com/repos/kaixuanjun/ADeona/contents/feedback/inbox/2026/${FIRST_ID}.json`,
  );
  const { body, envelope } = decodeGitHubBody(calls[0].init);
  assert.equal(body.branch, "main");
  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = await decryptFeedback(envelope, key);
  assert.deepEqual(plaintext, {
    schema: "adeona-feedback-v1",
    uploader: "匿名",
    clientVersion: "",
    modelVersion: "",
    receivedAt: NOW_ISO,
    lines: [{ text: "广告", label: 1, source: "missed_ad" }],
  });
});

test("POST /v1/feedback: FEEDBACK_REPO and FEEDBACK_BRANCH override the defaults", async () => {
  const env = { ...ENV, FEEDBACK_REPO: "example/Test_Repo", FEEDBACK_BRANCH: "release/feedback" };
  const calls = [];
  const response = await handleRequest(makeRequest(validPayload()), env, {
    fetchImpl: mockFetch(calls),
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  assert.equal(response.status, 200);
  assert.equal(calls[0].url, `https://api.github.com/repos/example/Test_Repo/contents/feedback/inbox/2026/${FIRST_ID}.json`);
  const { body } = decodeGitHubBody(calls[0].init);
  assert.equal(body.branch, "release/feedback");
  assert.equal(body.message, `feedback: ${FIRST_ID}`);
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
    const calls = [];
    const response = await handleRequest(makeRequest(payload), ENV, {
      fetchImpl: mockFetch(calls),
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    assert.equal(response.status, 200);
    const key = await importFeedbackKey(TEST_KEY_B64);
    const plaintext = await decryptFeedback(decodeGitHubBody(calls[0].init).envelope, key);
    assert.equal(plaintext.uploader, normalizeUploader(uploader));
  }
});

test("POST /v1/feedback: invalid, blank, mixed and oversized-line documents reject the whole batch before fetch", async () => {
  const doc = (...lines) => lines.map((line) => JSON.stringify(line)).join("\n");
  const longText = "a".repeat(4001);
  const lines2001 = Array.from({ length: MAX_LINES + 1 }, (_, i) => JSON.stringify(validLine({ text: `line ${i}` }))).join("\n");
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
    { code: "invalid_source", payload: validPayload({ document: doc(validLine(), { text: "主动反馈", label: 1, source: "feedback" }) }) },
    { code: "invalid_label", payload: validPayload({ document: doc(validLine(), { text: "负样本", label: 0, source: "missed_ad" }) }) },
    { code: "invalid_text", payload: validPayload({ document: doc(validLine(), { text: "   ", label: 1, source: "missed_ad" }) }) },
    { code: "text_too_long", payload: validPayload({ document: doc(validLine({ text: longText })) }) },
    { code: "too_many_lines", payload: validPayload({ document: lines2001 }) },
  ];

  let fetchCalls = 0;
  const fetchImpl = async () => {
    fetchCalls += 1;
    throw new Error("fetch must not be called for invalid input");
  };

  for (const { code, payload } of cases) {
    // Even without any Worker secrets, validation runs first and returns 400.
    const response = await handleRequest(makeRequest(payload), {}, { fetchImpl, now: NOW, randomBytes: deterministicRandom() });
    await assertErrorResponse(response, 400, code);
  }
  assert.equal(fetchCalls, 0);

  for (const raw of ["null", "[]", '"string"', "42"]) {
    const response = await handleRequest(makeRequest(raw, { raw: true }), ENV, { fetchImpl, now: NOW });
    await assertErrorResponse(response, 400, "invalid_payload");
  }
  assert.equal(fetchCalls, 0);
});

test("POST /v1/feedback: malformed JSON/UTF-8 and bodies over 2 MiB -> 400/413 before fetch", async () => {
  let fetchCalls = 0;
  const fetchImpl = async () => {
    fetchCalls += 1;
    throw new Error("fetch must not be called");
  };

  let response = await handleRequest(makeRequest("{broken", { raw: true }), ENV, { fetchImpl, now: NOW });
  await assertErrorResponse(response, 400, "invalid_json");

  response = await handleRequest(makeRequest("", { raw: true }), ENV, { fetchImpl, now: NOW });
  await assertErrorResponse(response, 400, "invalid_json");

  response = await handleRequest(makeRequest(new Uint8Array([0xff, 0xfe, 0xfd]), { raw: true }), ENV, { fetchImpl, now: NOW });
  await assertErrorResponse(response, 400, "invalid_utf8");

  const oversized = JSON.stringify({ ...validPayload(), document: "a".repeat(MAX_BODY_BYTES) });
  assert.ok(Buffer.byteLength(oversized) > MAX_BODY_BYTES);
  response = await handleRequest(makeRequest(oversized, { raw: true }), ENV, { fetchImpl, now: NOW });
  await assertErrorResponse(response, 413, "request_too_large");

  assert.equal(fetchCalls, 0);
});

test("POST /v1/feedback: missing/invalid secrets -> 500 server_misconfigured, no fetch and no leaks", async () => {
  const badEnvs = [
    { ...ENV, GITHUB_TOKEN: undefined },
    { ...ENV, GITHUB_TOKEN: "   " },
    { ...ENV, FEEDBACK_AES_KEY: undefined },
    { ...ENV, FEEDBACK_AES_KEY: "" },
    { ...ENV, FEEDBACK_AES_KEY: "not-base64!!" },
    { ...ENV, FEEDBACK_AES_KEY: Buffer.alloc(16).toString("base64") },
    { ...ENV, FEEDBACK_AES_KEY: Buffer.alloc(33).toString("base64") },
    { ...ENV, FEEDBACK_REPO: "not-a-repo" },
    { ...ENV, FEEDBACK_BRANCH: "../main" },
  ];
  let fetchCalls = 0;
  const fetchImpl = async () => {
    fetchCalls += 1;
    throw new Error("fetch must not be called");
  };
  for (const env of badEnvs) {
    const response = await handleRequest(makeRequest(validPayload()), env, {
      fetchImpl,
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    const body = await assertErrorResponse(response, 500, "server_misconfigured");
    const text = JSON.stringify(body);
    assert.equal(text.includes(TEST_TOKEN), false);
    assert.equal(text.includes(TEST_KEY_B64), false);
    assert.equal(text.includes("这是一条漏拦广告"), false);
  }
  assert.equal(fetchCalls, 0);
});

test("POST /v1/feedback: 409/422 conflicts retry with fresh id/IV and eventually succeed", async () => {
  const calls = [];
  const responses = [
    { status: 409, body: { message: "conflict DO_NOT_LEAK" } },
    { status: 422, body: { message: "sha mismatch DO_NOT_LEAK" } },
    { status: 201, body: { content: { path: "ok" } } },
  ];
  const response = await handleRequest(makeRequest(validPayload()), ENV, {
    fetchImpl: mockFetch(calls, responses),
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true, id: "20261222-110000-000003", accepted: 1 });
  assert.equal(calls.length, 3);

  const expectedIds = ["20261222-110000-000001", "20261222-110000-000002", "20261222-110000-000003"];
  const key = await importFeedbackKey(TEST_KEY_B64);
  for (let i = 0; i < calls.length; i += 1) {
    const url = `https://api.github.com/repos/kaixuanjun/ADeona/contents/feedback/inbox/2026/${expectedIds[i]}.json`;
    assert.equal(calls[i].url, url);
    assert.equal(calls[i].init.method, "PUT");
    const { body, envelope } = decodeGitHubBody(calls[i].init);
    assert.equal(envelope.id, expectedIds[i]);
    assert.equal(body.message, `feedback: ${expectedIds[i]}`);
    assert.equal(body.branch, "main");
    assert.equal("sha" in body, false);
    assert.equal(await decryptFeedback(envelope, key).then((p) => p.uploader), "测试用户");
  }
});

test("POST /v1/feedback: conflict retries stop after 4 attempts with 502 github_conflict", async () => {
  const calls = [];
  const responses = Array.from({ length: 6 }, () => ({
    status: 409,
    body: { message: "upstream DO_NOT_LEAK" },
  }));
  const response = await handleRequest(makeRequest(validPayload()), ENV, {
    fetchImpl: mockFetch(calls, responses),
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  const errorBody = await assertErrorResponse(response, 502, "github_conflict");
  assert.equal(calls.length, 4, "1 initial attempt + 3 retries");
  const ids = calls.map(({ init }) => decodeGitHubBody(init).envelope.id);
  assert.deepEqual(ids, [
    "20261222-110000-000001",
    "20261222-110000-000002",
    "20261222-110000-000003",
    "20261222-110000-000004",
  ]);
  const text = JSON.stringify(errorBody);
  assert.equal(text.includes("DO_NOT_LEAK"), false);
  assert.equal(text.includes("这是一条漏拦广告"), false);
});

test("POST /v1/feedback: non-conflict GitHub failures and network errors -> 502 github_upload_failed without retry/leak", async () => {
  let calls = [];
  let response = await handleRequest(makeRequest(validPayload()), ENV, {
    fetchImpl: mockFetch(calls, [{ status: 401, body: { message: "bad credentials DO_NOT_LEAK" } }]),
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  let errorBody = await assertErrorResponse(response, 502, "github_upload_failed");
  assert.equal(calls.length, 1);
  let text = JSON.stringify(errorBody);
  assert.equal(text.includes("DO_NOT_LEAK"), false);
  assert.equal(text.includes(TEST_TOKEN), false);
  assert.equal(text.includes("这是一条漏拦广告"), false);

  calls = [];
  response = await handleRequest(makeRequest(validPayload()), ENV, {
    fetchImpl: mockFetch(calls, [{ throw: true, message: "network exploded DO_NOT_LEAK" }]),
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  errorBody = await assertErrorResponse(response, 502, "github_upload_failed");
  assert.equal(calls.length, 1);
  text = JSON.stringify(errorBody);
  assert.equal(text.includes("DO_NOT_LEAK"), false);
});

test("POST /v1/feedback: 2000 valid lines are accepted end-to-end", async () => {
  const lines = Array.from({ length: MAX_LINES }, (_, i) => JSON.stringify(validLine({ text: `广告 ${i}` })));
  const payload = validPayload({ document: lines.join("\n") });
  assert.ok(Buffer.byteLength(payload.document) < MAX_BODY_BYTES);
  const calls = [];
  const response = await handleRequest(makeRequest(payload), ENV, {
    fetchImpl: mockFetch(calls),
    now: NOW,
    randomBytes: deterministicRandom(),
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true, id: FIRST_ID, accepted: MAX_LINES });
  assert.equal(calls.length, 1);
  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = await decryptFeedback(decodeGitHubBody(calls[0].init).envelope, key);
  assert.equal(plaintext.lines.length, MAX_LINES);
  assert.equal(plaintext.lines[1999].text, "广告 1999");
});

test("GET /health and routing: health without secrets, 404/405 with Allow headers", async () => {
  assert.equal(typeof worker.fetch, "function");
  let fetchCalls = 0;
  const fetchImpl = async () => {
    fetchCalls += 1;
    throw new Error("no network expected");
  };
  const deps = { fetchImpl, now: NOW, randomBytes: deterministicRandom() };

  let response = await handleRequest(makeRequest(undefined, { method: "GET", path: "/health" }), {}, deps);
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "application/json; charset=utf-8");
  assert.deepEqual(await response.json(), { ok: true });

  response = await handleRequest(makeRequest(undefined, { method: "GET", path: "/health?probe=1" }), {}, deps);
  assert.equal(response.status, 200);

  response = await handleRequest(makeRequest(validPayload(), { path: "/health" }), ENV, deps);
  assert.equal(response.status, 405);
  assert.equal(response.headers.get("allow"), "GET");
  assert.deepEqual(await response.json(), { ok: false, error: "method_not_allowed" });

  response = await handleRequest(makeRequest(undefined, { method: "DELETE", path: "/health" }), ENV, deps);
  assert.equal(response.status, 405);
  assert.equal(response.headers.get("allow"), "GET");

  response = await handleRequest(makeRequest(undefined, { method: "GET", path: "/v1/feedback" }), ENV, deps);
  assert.equal(response.status, 405);
  assert.equal(response.headers.get("allow"), "POST");
  assert.deepEqual(await response.json(), { ok: false, error: "method_not_allowed" });

  response = await handleRequest(makeRequest(undefined, { method: "PUT", path: "/v1/feedback" }), ENV, deps);
  assert.equal(response.status, 405);
  assert.equal(response.headers.get("allow"), "POST");

  for (const path of ["/", "/v1", "/v1/feedback/", "/v2/feedback", "/unknown"]) {
    response = await handleRequest(makeRequest(undefined, { method: "GET", path }), ENV, deps);
    await assertErrorResponse(response, 404, "not_found");
  }
  assert.equal(fetchCalls, 0);
});

test("request handling never writes user text, tokens or upstream bodies to the console", async () => {
  const original = {};
  const logged = [];
  for (const method of ["log", "info", "warn", "error", "debug"]) {
    original[method] = console[method];
    console[method] = (...args) => logged.push({ method, args });
  }
  try {
    let calls = [];
    let response = await handleRequest(makeRequest(validPayload()), ENV, {
      fetchImpl: mockFetch(calls, [{ status: 201 }]),
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    assert.equal(response.status, 200);

    calls = [];
    response = await handleRequest(makeRequest(validPayload({ document: JSON.stringify({ text: "PRIVATE_USER_TEXT", label: 1, source: "feedback" }) })), ENV, {
      fetchImpl: mockFetch(calls),
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    assert.equal(response.status, 400);

    calls = [];
    response = await handleRequest(makeRequest(validPayload({ uploader: "PRIVATE_USER_TEXT" })), ENV, {
      fetchImpl: mockFetch(calls, [{ status: 500, body: { message: "PRIVATE_USER_TEXT upstream" } }]),
      now: NOW,
      randomBytes: deterministicRandom(),
    });
    assert.equal(response.status, 502);
    assert.equal(calls.length, 1);
  } finally {
    for (const method of Object.keys(original)) console[method] = original[method];
  }
  assert.equal(logged.length, 0);
});
