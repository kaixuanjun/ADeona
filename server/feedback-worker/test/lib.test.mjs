import test from "node:test";
import assert from "node:assert/strict";
import { createCipheriv } from "node:crypto";

import {
  ANONYMOUS_UPLOADER,
  ConfigurationError,
  DEFAULT_FEEDBACK_BRANCH,
  DEFAULT_FEEDBACK_REPO,
  FEEDBACK_AAD,
  MAX_BODY_BYTES,
  MAX_DOCUMENT_BYTES,
  MAX_LINES,
  MAX_TEXT_CHARS,
  MAX_UPLOADER_CHARS,
  ValidationError,
  base64ToBytes,
  buildPlaintext,
  bytesToBase64,
  charCount,
  createFeedbackId,
  decryptFeedback,
  encryptFeedback,
  feedbackIdForDate,
  feedbackPath,
  githubContentsUrl,
  importFeedbackKey,
  normalizeBranch,
  normalizeLine,
  normalizeMeta,
  normalizeUploader,
  parseFeedbackDocument,
  parseRepo,
  publishFeedback,
  putFeedbackFile,
  resolveGithubConfig,
  validateFeedbackPayload,
} from "../src/lib.js";

const TEST_KEY_BYTES = Uint8Array.from({ length: 32 }, (_, i) => i + 1);
const TEST_KEY_B64 = Buffer.from(TEST_KEY_BYTES).toString("base64");
const TEST_ID = "20261222-110000-ab12cd";
const FIXED_DATE = new Date("2026-12-22T11:00:00.000Z");
const FIXED_ISO = FIXED_DATE.toISOString();
const utf8Encoder = new TextEncoder();

function validLine(overrides = {}) {
  return { text: "这是一条漏拦广告", label: 1, source: "missed_ad", ...overrides };
}

function validPayload(overrides = {}) {
  return {
    schema: "adeona-feedback-v1",
    consent: true,
    uploader: "测试用户",
    clientVersion: "1.2.0",
    modelVersion: "2026.12.1",
    document: `${JSON.stringify(validLine())}\n`,
    ...overrides,
  };
}

function expectValidationError(fn, code, status = 400) {
  assert.throws(fn, (error) => {
    assert.ok(error instanceof ValidationError, `expected ValidationError, got ${error}`);
    assert.equal(error.name, "ValidationError");
    assert.equal(error.code, code);
    assert.equal(error.status, status);
    return true;
  });
}

test("normalizeLine keeps a minimal missed_ad line and exactly label=1", () => {
  assert.deepEqual(normalizeLine({ text: "ad", label: 1, source: "missed_ad" }), {
    text: "ad",
    label: 1,
    source: "missed_ad",
  });
  for (const label of [0, 2, -1, "1", true, null, undefined]) {
    expectValidationError(() => normalizeLine({ text: "ad", label, source: "missed_ad" }), "invalid_label");
  }
});

test("normalizeLine rejects every non-missed_ad source, including mixed documents", () => {
  for (const source of ["feedback", "ads", "", undefined, null, 1]) {
    expectValidationError(() => normalizeLine({ text: "ad", label: 1, source }), "invalid_source");
  }
  const document = [
    JSON.stringify(validLine()),
    JSON.stringify({ text: "用户主动反馈", label: 1, source: "feedback" }),
  ].join("\n");
  expectValidationError(() => parseFeedbackDocument(document), "invalid_source");

  const labelZero = [
    JSON.stringify(validLine()),
    JSON.stringify({ text: "not an ad", label: 0, source: "missed_ad" }),
  ].join("\n");
  expectValidationError(() => parseFeedbackDocument(labelZero), "invalid_label");
});

test("normalizeLine validates text: non-blank string, <= 4000 Unicode code points", () => {
  for (const text of ["", "   ", "\t\r\n", undefined, null, 42, {}]) {
    expectValidationError(() => normalizeLine({ text, label: 1, source: "missed_ad" }), "invalid_text");
  }
  assert.equal(charCount("🙂".repeat(MAX_TEXT_CHARS)), MAX_TEXT_CHARS);
  assert.equal(normalizeLine({ text: "a".repeat(MAX_TEXT_CHARS), label: 1, source: "missed_ad" }).text.length, MAX_TEXT_CHARS);
  assert.equal(normalizeLine({ text: "🙂".repeat(MAX_TEXT_CHARS), label: 1, source: "missed_ad" }).text.length, MAX_TEXT_CHARS * 2);
  expectValidationError(
    () => normalizeLine({ text: "a".repeat(MAX_TEXT_CHARS + 1), label: 1, source: "missed_ad" }),
    "text_too_long",
  );
  expectValidationError(
    () => normalizeLine({ text: "🙂".repeat(MAX_TEXT_CHARS + 1), label: 1, source: "missed_ad" }),
    "text_too_long",
  );
});

test("normalizeLine keeps only whitelisted optional fields and rejects malformed ones", () => {
  const line = normalizeLine({
    text: "ad",
    label: 1,
    source: "missed_ad",
    app: "微信",
    package: "com.tencent.mm",
    score: 0.98,
    timestamp: 1790000000000,
    model_version: "2026.12.1",
    notification_id: 77,
    title: "DO_NOT_STORE",
    deviceId: "secret-device",
    prompt: "DO_NOT_STORE",
    nested: { text: "DO_NOT_STORE" },
  });
  assert.deepEqual(line, {
    text: "ad",
    label: 1,
    source: "missed_ad",
    app: "微信",
    package: "com.tencent.mm",
    score: 0.98,
    timestamp: 1790000000000,
    model_version: "2026.12.1",
    notification_id: 77,
  });
  assert.equal(JSON.stringify(line).includes("DO_NOT_STORE"), false);
  assert.equal("title" in line, false);
  assert.equal("deviceId" in line, false);

  const badOptional = [
    { app: 1 },
    { app: "a".repeat(257) },
    { package: {} },
    { model_version: 5 },
    { model_version: "v".repeat(65) },
    { score: "0.5" },
    { score: 1.01 },
    { score: -0.01 },
    { score: Number.NaN },
    { timestamp: "1790000000000" },
    { notification_id: "7" },
  ];
  for (const extra of badOptional) {
    expectValidationError(() => normalizeLine(validLine(extra)), "invalid_line_field");
  }
  assert.equal(normalizeLine(validLine({ app: "a".repeat(256) })).app.length, 256);
});

test("parseFeedbackDocument handles blank lines, CRLF, bad JSON and size limits", () => {
  const doc = `${JSON.stringify(validLine({ text: "first" }))}\r\n${JSON.stringify(validLine({ text: "second" }))}\n\n`;
  assert.equal(parseFeedbackDocument(doc).length, 2);

  expectValidationError(() => parseFeedbackDocument(""), "empty_document");
  expectValidationError(() => parseFeedbackDocument("\n \r\n\t"), "empty_document");
  expectValidationError(
    () => parseFeedbackDocument(`${JSON.stringify(validLine())}\n\n${JSON.stringify(validLine())}`),
    "invalid_line_blank",
  );
  expectValidationError(() => parseFeedbackDocument(`\n${JSON.stringify(validLine())}`), "invalid_line_blank");
  expectValidationError(() => parseFeedbackDocument("{not json"), "invalid_line_json");
  expectValidationError(() => parseFeedbackDocument("[]"), "invalid_line");
  expectValidationError(() => parseFeedbackDocument('{"text":"ad","label":1,"source":"missed_ad"} trailing'), "invalid_line_json");
  expectValidationError(() => parseFeedbackDocument(42), "invalid_document");

  const lines2000 = Array.from({ length: MAX_LINES }, (_, i) => JSON.stringify(validLine({ text: `line ${i}` }))).join("\n");
  assert.equal(parseFeedbackDocument(lines2000).length, MAX_LINES);
  assert.equal(parseFeedbackDocument(`${lines2000}\n`).length, MAX_LINES);
  const lines2001 = `${lines2000}\n${JSON.stringify(validLine({ text: "one too many" }))}`;
  expectValidationError(() => parseFeedbackDocument(lines2001), "too_many_lines");

  assert.equal(documentByteLength("x".repeat(MAX_DOCUMENT_BYTES)), MAX_BODY_BYTES);
  expectValidationError(() => parseFeedbackDocument("x".repeat(MAX_DOCUMENT_BYTES + 1)), "document_too_large", 413);
});

function documentByteLength(value) {
  return utf8Encoder.encode(value).byteLength;
}

test("validateFeedbackPayload enforces schema and explicit consent and returns only known top-level fields", () => {
  const payload = validPayload({ extraTopLevel: "DO_NOT_STORE" });
  const result = validateFeedbackPayload(payload);
  assert.deepEqual(Object.keys(result), ["uploader", "clientVersion", "modelVersion", "lines"]);
  assert.equal(JSON.stringify(result).includes("DO_NOT_STORE"), false);
  assert.equal(result.lines.length, 1);

  for (const schema of [undefined, "", "adeona-feedback-v2", "adeona-feedback-v1 ", null]) {
    expectValidationError(() => validateFeedbackPayload(validPayload({ schema })), "schema_mismatch");
  }
  for (const consent of [false, undefined, null, "true", 1, 0]) {
    expectValidationError(() => validateFeedbackPayload(validPayload({ consent })), "consent_required");
  }
  for (const uploader of [42, null, [], {}]) {
    expectValidationError(() => validateFeedbackPayload(validPayload({ uploader })), "invalid_uploader");
  }
  for (const key of ["clientVersion", "modelVersion"]) {
    for (const value of [42, null, [], {}]) {
      expectValidationError(() => validateFeedbackPayload(validPayload({ [key]: value })), `invalid_${key}`);
    }
  }
  expectValidationError(() => validateFeedbackPayload(validPayload({ document: null })), "invalid_document");
  expectValidationError(() => validateFeedbackPayload(validPayload({ document: [] })), "invalid_document");
  for (const bad of [null, undefined, [], "x", 3]) {
    expectValidationError(() => validateFeedbackPayload(bad), "invalid_payload");
  }
});

test("uploader normalization: trim, controls removed, blank -> 匿名, <= 32 code points", () => {
  for (const input of [undefined, null, 42, "", "   ", "\u0000\u0007 \n\t", "\u202E\u200F\u2066\uFEFF"]) {
    assert.equal(normalizeUploader(input), ANONYMOUS_UPLOADER);
  }
  assert.equal(ANONYMOUS_UPLOADER, "匿名");
  assert.equal(normalizeUploader("  小明\u0000  "), "小明");
  assert.equal(normalizeUploader("a\u0000b\u202Ec\u200Fd\u2066e"), "abcde");
  assert.equal(normalizeUploader("A\u200DB"), "A\u200DB", "ZWJ joins emoji/scripts and is kept");
  assert.equal(normalizeUploader("👨‍👩‍👧‍👦"), "👨‍👩‍👧‍👦");

  const exactly32 = "a".repeat(MAX_UPLOADER_CHARS);
  assert.equal(normalizeUploader(exactly32), exactly32);
  assert.equal(normalizeUploader("a".repeat(MAX_UPLOADER_CHARS + 10)), exactly32);
  assert.equal(charCount(normalizeUploader("🙂".repeat(40))), MAX_UPLOADER_CHARS);
  assert.equal(normalizeUploader(`${"a".repeat(31)} b`), "a".repeat(31));
  assert.equal(charCount(normalizeUploader(`${"a".repeat(31)} b`)), 31);

  assert.equal(normalizeMeta(`  ${"v".repeat(80)}\n`), "v".repeat(64));
  assert.equal(normalizeMeta("1.2.0\u0000"), "1.2.0");
  assert.equal(normalizeMeta(undefined), "");
});

test("UTC ids and inbox paths use yyyyMMdd-HHmmss-<6 lowercase hex>", () => {
  assert.equal(feedbackIdForDate(FIXED_DATE, "ab12cd"), TEST_ID);
  assert.equal(feedbackIdForDate(new Date("2026-01-02T03:04:05.000Z"), "00000a"), "20260102-030405-00000a");
  assert.equal(feedbackIdForDate(new Date("2026-12-31T23:59:59.999Z"), "ffffff"), "20261231-235959-ffffff");

  let randomArgs = null;
  const id = createFeedbackId(FIXED_DATE, (length) => {
    randomArgs = length;
    return Uint8Array.of(0xab, 0x12, 0xcd);
  });
  assert.equal(randomArgs, 3);
  assert.equal(id, TEST_ID);

  for (const badId of ["", "bad", "20261222-110000-AB12CD", "20261222-110000-ab12c", "20261222-110000-ab12cde", "../20261222-110000-ab12cd"]) {
    assert.throws(() => feedbackPath(badId), /invalid_feedback_id/);
  }
  assert.equal(feedbackPath(TEST_ID), "feedback/inbox/2026/20261222-110000-ab12cd.json");

  assert.throws(() => feedbackIdForDate(FIXED_DATE, "xyz123"), /invalid_random_hex/);
  assert.throws(() => feedbackIdForDate(FIXED_DATE, "ABCDEF"), /invalid_random_hex/);
  assert.throws(() => feedbackIdForDate(new Date("invalid"), "abcdef"), /invalid_date/);
});

test("feedbackIdForDate always formats in UTC", () => {
  const date = new Date(Date.UTC(2026, 11, 22, 11, 0, 0));
  assert.equal(feedbackIdForDate(date, "ab12cd"), "20261222-110000-ab12cd");
  date.setTime(date.getTime() + 24 * 60 * 60 * 1000);
  assert.equal(feedbackIdForDate(date, "ab12cd"), "20261223-110000-ab12cd");
});

test("importFeedbackKey accepts only base64 decoding to exactly 32 bytes", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  assert.equal(key.type, "secret");
  assert.deepEqual([...key.usages].sort(), ["decrypt", "encrypt"]);
  assert.equal(key.extractable, false);
  await importFeedbackKey(`  ${TEST_KEY_B64}\n`);

  for (const bad of [undefined, null, "", "not-base64!!", Buffer.alloc(31).toString("base64"), Buffer.alloc(33).toString("base64"), TEST_KEY_B64.replace(/=+$/, "") + "A"]) {
    await assert.rejects(() => importFeedbackKey(bad), (error) => error instanceof ConfigurationError);
  }
});

test("base64 helpers use standard padded base64 and reject malformed input", () => {
  for (const bytes of [new Uint8Array(0), Uint8Array.of(0, 1, 2), Uint8Array.from({ length: 1000 }, (_, i) => i % 256)]) {
    const encoded = bytesToBase64(bytes);
    assert.equal(encoded, Buffer.from(bytes).toString("base64"));
    assert.deepEqual(base64ToBytes(encoded), bytes);
  }
  for (const bad of ["a", "ab", "abc", "a===", "!!!!", "YWJj\n", "YW Jj"]) {
    assert.throws(() => base64ToBytes(bad), /invalid_base64/);
  }
});

test("AES-256-GCM envelope has exact fields, random IV length, and decrypts round-trip", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = {
    schema: "adeona-feedback-v1",
    uploader: "测试用户",
    clientVersion: "1.2.0",
    modelVersion: "2026.12.1",
    receivedAt: FIXED_ISO,
    lines: [validLine({ text: "需要拦截的广告文本🚫" })],
  };
  const iv = Uint8Array.from({ length: 12 }, (_, i) => i + 1);
  const envelope = await encryptFeedback({ plaintext, id: TEST_ID, key, iv });

  assert.deepEqual(Object.keys(envelope), ["v", "id", "alg", "iv", "data"]);
  assert.deepEqual(envelope, {
    v: 1,
    id: TEST_ID,
    alg: "A256GCM",
    iv: Buffer.from(iv).toString("base64"),
    data: envelope.data,
  });
  assert.deepEqual(base64ToBytes(envelope.iv), iv);
  assert.equal(envelope.v, 1);
  assert.equal(envelope.alg, "A256GCM");
  const dataBytes = base64ToBytes(envelope.data);
  assert.ok(dataBytes.byteLength > 16);
  assert.equal(dataBytes.byteLength, Buffer.byteLength(JSON.stringify(plaintext)) + 16);
  assert.equal(JSON.stringify(envelope).includes("需要拦截"), false);

  const decrypted = await decryptFeedback(envelope, key);
  assert.deepEqual(decrypted, plaintext);
});

test("AES-GCM ciphertext matches Node crypto with AAD adeona-feedback-v1: ct || 16-byte tag", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = buildPlaintext({
    uploader: "  匿名  ",
    clientVersion: "1.2.0",
    modelVersion: "",
    receivedAt: FIXED_ISO,
    lines: [validLine({ app: "微信" })],
  });
  const plaintextJson = JSON.stringify(plaintext);
  const iv = Uint8Array.from({ length: 12 }, (_, i) => 0xa0 + i);
  const envelope = await encryptFeedback({ plaintext, id: TEST_ID, key, iv });

  assert.equal(FEEDBACK_AAD, "adeona-feedback-v1");
  const cipher = createCipheriv("aes-256-gcm", TEST_KEY_BYTES, iv);
  cipher.setAAD(Buffer.from(FEEDBACK_AAD, "utf8"));
  const ciphertext = Buffer.concat([cipher.update(plaintextJson, "utf8"), cipher.final()]);
  const tag = cipher.getAuthTag();
  assert.equal(tag.length, 16);
  assert.equal(envelope.data, Buffer.concat([ciphertext, tag]).toString("base64"));
  assert.equal(base64ToBytes(envelope.data).byteLength, Buffer.byteLength(plaintextJson) + 16);
  assert.deepEqual(await decryptFeedback(envelope, key), plaintext);
  assert.equal(plaintext.uploader, "匿名");
});

test("AES-GCM rejects wrong AAD, tampered ciphertext/tag, truncation, wrong key and non-base64 fields", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  const otherKey = await importFeedbackKey(Buffer.alloc(32, 9).toString("base64"));
  const iv = new Uint8Array(12).fill(3);
  const plaintext = { schema: "adeona-feedback-v1", lines: [validLine()] };
  const envelope = await encryptFeedback({ plaintext, id: TEST_ID, key, iv });

  await assert.rejects(() => decryptFeedback(envelope, key, { aad: "adeona-feedback-v2" }));
  await assert.rejects(() => decryptFeedback(envelope, otherKey));

  // The envelope id is metadata outside the ciphertext (AAD is fixed by the
  // protocol to "adeona-feedback-v1"), so decryption itself does not bind it.
  assert.deepEqual(await decryptFeedback({ ...envelope, id: "20261222-110000-000000" }, key), plaintext);

  const data = base64ToBytes(envelope.data);
  const tampered = data.slice();
  tampered[tampered.length - 1] ^= 1;
  await assert.rejects(() => decryptFeedback({ ...envelope, data: bytesToBase64(tampered) }, key));

  const shortPlain = { schema: "adeona-feedback-v1" };
  const shortEnvelope = await encryptFeedback({ plaintext: shortPlain, id: TEST_ID, key, iv });
  const shortData = base64ToBytes(shortEnvelope.data);
  await assert.rejects(() => decryptFeedback({ ...shortEnvelope, data: bytesToBase64(shortData.subarray(0, 16)) }, key));

  await assert.rejects(() => decryptFeedback({ ...shortEnvelope, data: bytesToBase64(shortData.subarray(0, 15)) }, key), /ciphertext_too_short/);
  await assert.rejects(() => decryptFeedback({ ...shortEnvelope, data: bytesToBase64(shortData.subarray(0, 16)) }, key));

  const raw = base64ToBytes(shortEnvelope.data);
  await assert.rejects(() => decryptFeedback({ ...shortEnvelope, data: bytesToBase64(raw.subarray(0, raw.length - 16)) }, key));
  await assert.rejects(() => decryptFeedback({ ...envelope, iv: "not base64" }, key), /invalid_base64/);
  await assert.rejects(() => decryptFeedback({ ...envelope, data: "not base64" }, key), /invalid_base64/);
  await assert.rejects(() => decryptFeedback({ ...envelope, v: 2 }, key), /invalid_envelope_version/);
  await assert.rejects(() => decryptFeedback({ ...envelope, alg: "A128GCM" }, key), /invalid_envelope_alg/);
  await assert.rejects(() => decryptFeedback({ ...envelope, id: "" }, key), /invalid_envelope_id/);
  await assert.rejects(() => decryptFeedback({ v: 1, id: TEST_ID, alg: "A256GCM", iv: envelope.iv }, key), /invalid_envelope_fields/);
  await assert.rejects(() => decryptFeedback(null, key), /invalid_envelope/);
});

test("encryptFeedback generates a fresh 12-byte IV when none is supplied", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = { schema: "adeona-feedback-v1", lines: [validLine()] };
  const a = await encryptFeedback({ plaintext, id: TEST_ID, key });
  const b = await encryptFeedback({ plaintext, id: TEST_ID, key });
  assert.equal(base64ToBytes(a.iv).byteLength, 12);
  assert.equal(base64ToBytes(b.iv).byteLength, 12);
  assert.notEqual(a.iv, b.iv);
  assert.notEqual(a.data, b.data);
  assert.deepEqual(await decryptFeedback(a, key), plaintext);
  assert.deepEqual(await decryptFeedback(b, key), plaintext);
});

test("encryptFeedback validates the injected IV and id", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  const plaintext = { schema: "adeona-feedback-v1", lines: [validLine()] };
  await assert.rejects(() => encryptFeedback({ plaintext, id: TEST_ID, key, iv: new Uint8Array(11) }), /iv_must_be_12_bytes/);
  await assert.rejects(() => encryptFeedback({ plaintext, id: TEST_ID, key, iv: new Uint8Array(13) }), /iv_must_be_12_bytes/);
  await assert.rejects(() => encryptFeedback({ plaintext, id: "", key }), /invalid_feedback_id/);
  await assert.rejects(() => encryptFeedback({ plaintext, id: "bad\nid", key }), /invalid_feedback_id/);
});

test("buildPlaintext strips unknown top-level and line fields and re-normalizes metadata", () => {
  const plaintext = buildPlaintext({
    uploader: "  Bob\u0000 ",
    clientVersion: "  1.2.0\u0000 ",
    modelVersion: "m".repeat(70),
    receivedAt: FIXED_ISO,
    lines: [{ ...validLine(), secret: "DO_NOT_STORE", prompt: "DO_NOT_STORE" }],
    extra: "DO_NOT_STORE",
  });
  assert.deepEqual(Object.keys(plaintext), ["schema", "uploader", "clientVersion", "modelVersion", "receivedAt", "lines"]);
  assert.equal(plaintext.uploader, "Bob");
  assert.equal(plaintext.clientVersion, "1.2.0");
  assert.equal(plaintext.modelVersion.length, 64);
  assert.equal(plaintext.lines[0].secret, undefined);
  assert.equal(JSON.stringify(plaintext).includes("DO_NOT_STORE"), false);
  expectValidationError(() => buildPlaintext({ receivedAt: FIXED_ISO, lines: [] }), "empty_document");
  expectValidationError(() => buildPlaintext({ receivedAt: "", lines: [validLine()] }), "invalid_received_at");
  expectValidationError(
    () => buildPlaintext({ receivedAt: FIXED_ISO, lines: [validLine({ source: "feedback" })] }),
    "invalid_source",
  );
});

test("repository, branch and Contents API URL validation", () => {
  assert.deepEqual(parseRepo("kaixuanjun/ADeona"), { owner: "kaixuanjun", name: "ADeona", slug: "kaixuanjun/ADeona" });
  for (const bad of ["", "bad", "a/b/c", "/repo", "owner/", "../x", "owner/..", "owner/repo name", "owner/repo\n", null, 1]) {
    assert.throws(() => parseRepo(bad), (error) => error instanceof ConfigurationError);
  }
  assert.equal(normalizeBranch("main"), "main");
  assert.equal(normalizeBranch(" release/1.0 "), "release/1.0");
  for (const bad of ["", "   ", "a b", "x..y", "/main", "main/", "main//x", ".hidden", "main.lock", "main;drop", "a\nb", null]) {
    assert.throws(() => normalizeBranch(bad), (error) => error instanceof ConfigurationError);
  }
  assert.equal(
    githubContentsUrl("kaixuanjun/ADeona", "feedback/inbox/2026/20261222-110000-ab12cd.json"),
    "https://api.github.com/repos/kaixuanjun/ADeona/contents/feedback/inbox/2026/20261222-110000-ab12cd.json",
  );
  assert.equal(githubContentsUrl({ owner: "a", name: "b" }, "x/y.json"), "https://api.github.com/repos/a/b/contents/x/y.json");
  for (const badPath of ["", "/abs", "a/../b", "a//b", "a/b c", "a/./b", "../x"]) {
    assert.throws(() => githubContentsUrl("a/b", badPath), (error) => error instanceof ConfigurationError);
  }
});

test("resolveGithubConfig defaults repo/branch and requires token", () => {
  assert.deepEqual(resolveGithubConfig({ GITHUB_TOKEN: " token " }), {
    token: "token",
    repo: { owner: "kaixuanjun", name: "ADeona", slug: DEFAULT_FEEDBACK_REPO },
    branch: DEFAULT_FEEDBACK_BRANCH,
  });
  assert.equal(resolveGithubConfig({ GITHUB_TOKEN: "t", FEEDBACK_REPO: " ", FEEDBACK_BRANCH: "" }).repo.slug, "kaixuanjun/ADeona");
  assert.equal(resolveGithubConfig({ GITHUB_TOKEN: "t", FEEDBACK_BRANCH: "   " }).branch, "main");
});

test("resolveGithubConfig custom values and invalid values", () => {
  const config = resolveGithubConfig({
    GITHUB_TOKEN: " t ",
    FEEDBACK_REPO: "example/Test_Repo",
    FEEDBACK_BRANCH: " release/feedback ",
  });
  assert.deepEqual(config, {
    token: "t",
    repo: { owner: "example", name: "Test_Repo", slug: "example/Test_Repo" },
    branch: "release/feedback",
  });
  for (const env of [
    null,
    {},
    { GITHUB_TOKEN: "   " },
    { GITHUB_TOKEN: "bad\ntoken" },
    { GITHUB_TOKEN: "t", FEEDBACK_REPO: "no-slash" },
    { GITHUB_TOKEN: "t", FEEDBACK_BRANCH: "../main" },
  ]) {
    assert.throws(() => resolveGithubConfig(env), (error) => error instanceof ConfigurationError);
  }
});

test("putFeedbackFile sends PUT with base64 content, branch, token and optional sha", async () => {
  const calls = [];
  const envelope = { v: 1, id: TEST_ID, alg: "A256GCM", iv: "AAAA", data: "BBBB" };
  const fetchImpl = async (url, init) => {
    calls.push({ url, init });
    return new Response(JSON.stringify({ content: { path: "x" } }), { status: 201 });
  };
  const result = await putFeedbackFile({
    token: " test-token ",
    repo: "kaixuanjun/ADeona",
    branch: "main",
    path: "feedback/inbox/2026/20261222-110000-ab12cd.json",
    envelope,
    fetchImpl,
  });
  assert.deepEqual(result, { ok: true, status: 201 });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "https://api.github.com/repos/kaixuanjun/ADeona/contents/feedback/inbox/2026/20261222-110000-ab12cd.json");
  assert.equal(calls[0].init.method, "PUT");
  assert.equal(calls[0].init.headers.Authorization, "Bearer test-token");
  assert.equal(calls[0].init.headers.Accept, "application/vnd.github+json");
  assert.equal(calls[0].init.headers["Content-Type"], "application/json; charset=utf-8");
  const body = JSON.parse(calls[0].init.body);
  assert.deepEqual(Object.keys(body).sort(), ["branch", "content", "message"]);
  assert.equal(body.branch, "main");
  assert.equal(body.message, `feedback: ${TEST_ID}`);
  assert.equal("sha" in body, false);
  assert.equal(Buffer.from(body.content, "base64").toString("utf8"), JSON.stringify(envelope));
  assert.equal(body.content, bytesToBase64(utf8Encoder.encode(JSON.stringify(envelope))));

  const withSha = [];
  await putFeedbackFile({
    token: "t",
    repo: { owner: "a", name: "b" },
    branch: "release/1.0",
    path: "feedback/inbox/2026/20261222-110000-ab12cd.json",
    envelope,
    sha: "abc123",
    fetchImpl: async (url, init) => {
      withSha.push({ url, init });
      return new Response("{}", { status: 200 });
    },
  });
  const updateBody = JSON.parse(withSha[0].init.body);
  assert.equal(updateBody.sha, "abc123");
  assert.equal(updateBody.branch, "release/1.0");
});

test("putFeedbackFile classifies conflicts and errors without exposing upstream bodies", async () => {
  const envelope = { v: 1, id: TEST_ID, alg: "A256GCM", iv: "AAAA", data: "BBBB" };
  const base = {
    token: "t",
    repo: "kaixuanjun/ADeona",
    branch: "main",
    path: "feedback/inbox/2026/20261222-110000-ab12cd.json",
    envelope,
  };
  for (const status of [409, 422]) {
    const result = await putFeedbackFile({
      ...base,
      fetchImpl: async () =>
        new Response(JSON.stringify({ message: "user text DO_NOT_LEAK" }), { status }),
    });
    assert.deepEqual(result, { ok: false, conflict: true, status, code: "github_conflict" });
    assert.equal(JSON.stringify(result).includes("DO_NOT_LEAK"), false);
  }
  for (const status of [401, 403, 404, 500]) {
    const result = await putFeedbackFile({
      ...base,
      fetchImpl: async () =>
        new Response(JSON.stringify({ message: "DO_NOT_LEAK" }), { status }),
    });
    assert.deepEqual(result, { ok: false, conflict: false, status, code: "github_error" });
    assert.equal(JSON.stringify(result).includes("DO_NOT_LEAK"), false);
  }
  const network = await putFeedbackFile({
    ...base,
    fetchImpl: async () => {
      throw new Error("network with DO_NOT_LEAK");
    },
  });
  assert.deepEqual(network, { ok: false, conflict: false, status: 0, code: "github_network_error" });
});

// Keep module constants exercised in one place, guarding accidental drift.
test("exported limits match the protocol contract", () => {
  assert.equal(MAX_BODY_BYTES, 2 * 1024 * 1024);
  assert.equal(MAX_DOCUMENT_BYTES, 2 * 1024 * 1024);
  assert.equal(MAX_LINES, 2000);
  assert.equal(MAX_TEXT_CHARS, 4000);
  assert.equal(MAX_UPLOADER_CHARS, 32);
  assert.equal(DEFAULT_FEEDBACK_REPO, "kaixuanjun/ADeona");
  assert.equal(DEFAULT_FEEDBACK_BRANCH, "main");
});

test("publishFeedback retries conflicts with fresh ids and stops on success", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  const feedback = validateFeedbackPayload(validPayload());
  const github = resolveGithubConfig({ GITHUB_TOKEN: "t" });
  const requests = [];
  const responses = [409, 422, 201];
  let attempt = 0;
  let randomCounter = 0;
  const result = await publishFeedback({
    feedback,
    key,
    github,
    now: FIXED_DATE,
    randomBytes: (length) => {
      if (length === 3) return Uint8Array.of(0, 0, ++randomCounter);
      if (length === 12) return new Uint8Array(12).fill(7);
      throw new Error(`unexpected random length ${length}`);
    },
    fetchImpl: async (url, init) => {
      requests.push({ url, init });
      return new Response("{}", { status: responses[attempt++] });
    },
  });
  assert.deepEqual(result, { ok: true, id: "20261222-110000-000003", accepted: 1, attempts: 3 });
  assert.equal(requests.length, 3);
  assert.equal(randomCounter, 3);
  const ids = requests.map(({ init }) => JSON.parse(init.body).content);
  const envelopes = ids.map((content) => JSON.parse(Buffer.from(content, "base64").toString("utf8")));
  assert.deepEqual(envelopes.map((e) => e.id), [
    "20261222-110000-000001",
    "20261222-110000-000002",
    "20261222-110000-000003",
  ]);
  for (const envelope of envelopes) {
    const plaintext = await decryptFeedback(envelope, key);
    assert.equal(plaintext.receivedAt, FIXED_ISO);
    assert.equal(plaintext.uploader, "测试用户");
    assert.equal(plaintext.lines.length, 1);
  }
  assert.ok(requests.every(({ init }) => init.method === "PUT" && init.headers.Authorization === "Bearer t"));
  assert.ok(requests.every(({ init }) => JSON.parse(init.body).branch === "main"));
  assert.ok(requests.every(({ init }) => !("sha" in JSON.parse(init.body))));
});

test("publishFeedback exhausts 3 retries (4 attempts total), never returns text, and does not retry non-conflicts", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  const feedback = validateFeedbackPayload(validPayload());
  const github = resolveGithubConfig({ GITHUB_TOKEN: "t", FEEDBACK_BRANCH: "feedback-branch" });
  let calls = 0;
  let counter = 0;
  const conflictResult = await publishFeedback({
    feedback,
    key,
    github,
    now: FIXED_DATE,
    randomBytes: (length) => {
      if (length === 3) return Uint8Array.of(0, 0, ++counter);
      return new Uint8Array(12).fill(9);
    },
    fetchImpl: async () => {
      calls += 1;
      return new Response(JSON.stringify({ message: "仓库存放冲突" }), { status: 409 });
    },
  });
  assert.equal(calls, 4);
  assert.equal(counter, 4);
  assert.deepEqual(conflictResult, { ok: false, code: "github_conflict", status: 502, attempts: 4, lastStatus: 409 });

  calls = 0;
  let errorResult;
  let body = "";
  const fetchImpl = async (url, init) => {
    calls += 1;
    body = init.body;
    return new Response(JSON.stringify({ message: "DO_NOT_LEAK" }), { status: 401 });
  };
  errorResult = await publishFeedback({
    feedback,
    key,
    github,
    now: FIXED_DATE,
    randomBytes: (length) => (length === 3 ? Uint8Array.of(0, 0, 1) : new Uint8Array(12).fill(1)),
    fetchImpl,
  });
  assert.equal(calls, 1);
  assert.deepEqual(errorResult, { ok: false, code: "github_upload_failed", status: 502, attempts: 1 });
  assert.equal(JSON.stringify(errorResult).includes("DO_NOT_LEAK"), false);
  assert.equal(JSON.parse(body).branch, "feedback-branch");
});
