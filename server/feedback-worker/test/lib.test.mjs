import test from "node:test";
import assert from "node:assert/strict";
import { createCipheriv } from "node:crypto";

import {
  ACK_MAX_KEYS,
  ANONYMOUS_UPLOADER,
  ConfigurationError,
  EXPORT_DEFAULT_LIMIT,
  EXPORT_MAX_LIMIT,
  FEEDBACK_AAD,
  FEEDBACK_KV_PREFIX,
  FEEDBACK_KV_TTL_SECONDS,
  MAX_BODY_BYTES,
  MAX_DOCUMENT_BYTES,
  MAX_LINES,
  MAX_TEXT_CHARS,
  MAX_UPLOADER_CHARS,
  ValidationError,
  ackFeedback,
  base64ToBytes,
  buildPlaintext,
  bytesToBase64,
  charCount,
  createFeedbackId,
  decryptFeedback,
  encryptFeedback,
  exportFeedback,
  extractBearerToken,
  feedbackIdForDate,
  feedbackIdFromKey,
  feedbackKvKey,
  importFeedbackKey,
  isExportAuthorized,
  normalizeAckKeys,
  normalizeLine,
  normalizeMeta,
  normalizeUploader,
  parseExportLimit,
  parseFeedbackDocument,
  publishFeedbackToKv,
  resolveExportToken,
  resolveFeedbackKv,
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

test("normalizeLine accepts the three marked categories and rejects other missed_ad labels", () => {
  assert.deepEqual(normalizeLine({ text: "ad", label: 1, source: "missed_ad" }), {
    text: "ad",
    label: 1,
    source: "missed_ad",
  });
  for (const label of [0, 1]) {
    assert.deepEqual(normalizeLine({ text: "ad", label, source: "feedback" }), {
      text: "ad",
      label,
      source: "feedback",
    });
  }
  for (const label of [0, 2, -1, 0.5, "1", true, false, null, undefined]) {
    expectValidationError(() => normalizeLine({ text: "ad", label, source: "missed_ad" }), "invalid_label");
  }
});

test("normalizeLine rejects unknown sources and invalid feedback labels", () => {
  for (const source of ["ads", "Feedback", "MISSED_AD", "missed_ad ", "", undefined, null, 1]) {
    expectValidationError(() => normalizeLine({ text: "ad", label: 1, source }), "invalid_source");
  }
  for (const label of [2, -1, 0.5, 1.5, "0", "1", true, false, null, undefined, Number.NaN]) {
    expectValidationError(() => normalizeLine({ text: "ad", label, source: "feedback" }), "invalid_label");
  }
});

test("parseFeedbackDocument accepts mixed missed_ad and feedback lines and preserves source/label", () => {
  const lines = [
    validLine({ text: "漏拦广告" }),
    { text: "误拦正常通知", label: 0, source: "feedback" },
    { text: "准确拦截广告", label: 1, source: "feedback" },
  ];
  const document = `${lines.map((line) => JSON.stringify(line)).join("\n")}\n`;
  assert.deepEqual(parseFeedbackDocument(document), lines);
});

test("parseFeedbackDocument rejects unknown sources and invalid labels in mixed documents", () => {
  const badLines = [
    [{ text: "未知来源", label: 1, source: "ads" }, "invalid_source"],
    [{ text: "漏拦负标签", label: 0, source: "missed_ad" }, "invalid_label"],
    [{ text: "误拦标签 2", label: 2, source: "feedback" }, "invalid_label"],
    [{ text: "误拦布尔标签", label: true, source: "feedback" }, "invalid_label"],
    [{ text: "误拦浮点标签", label: 0.5, source: "feedback" }, "invalid_label"],
    [{ text: "误拦字符串标签", label: "0", source: "feedback" }, "invalid_label"],
  ];
  for (const [badLine, code] of badLines) {
    const document = [JSON.stringify(validLine()), JSON.stringify(badLine)].join("\n");
    expectValidationError(() => parseFeedbackDocument(document), code);
  }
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
  expectValidationError(
    () => normalizeLine({ text: "   ", label: 0, source: "feedback" }),
    "invalid_text",
  );
  expectValidationError(
    () => normalizeLine({ text: "a".repeat(MAX_TEXT_CHARS + 1), label: 1, source: "feedback" }),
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

test("UTC ids use yyyyMMdd-HHmmss-<6 lowercase hex>", () => {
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
    () => buildPlaintext({ receivedAt: FIXED_ISO, lines: [validLine({ source: "unknown" })] }),
    "invalid_source",
  );
  assert.deepEqual(
    buildPlaintext({
      receivedAt: FIXED_ISO,
      lines: [{ text: "误拦正常通知", label: 0, source: "feedback" }],
    }).lines,
    [{ text: "误拦正常通知", label: 0, source: "feedback" }],
  );
});

test("buildPlaintext and AES-GCM round trip preserve all three feedback categories", async () => {
  const lines = [
    validLine({ text: "漏拦广告" }),
    { text: "误拦正常通知", label: 0, source: "feedback" },
    { text: "准确拦截广告", label: 1, source: "feedback" },
  ];
  const plaintext = buildPlaintext({ uploader: "u", receivedAt: FIXED_ISO, lines });
  assert.deepEqual(plaintext.lines, lines);

  const key = await importFeedbackKey(TEST_KEY_B64);
  const envelope = await encryptFeedback({ plaintext, id: TEST_ID, key });
  assert.deepEqual(Object.keys(envelope), ["v", "id", "alg", "iv", "data"]);
  const decrypted = await decryptFeedback(envelope, key);
  assert.deepEqual(decrypted.lines, lines);
  assert.deepEqual(
    decrypted.lines.map((line) => [line.source, line.label]),
    [["missed_ad", 1], ["feedback", 0], ["feedback", 1]],
  );
});

test("KV keys, id mapping, TTL and export limits follow the storage contract", () => {
  assert.equal(FEEDBACK_KV_PREFIX, "inbox:");
  assert.equal(FEEDBACK_KV_TTL_SECONDS, 90 * 24 * 60 * 60);
  assert.equal(EXPORT_DEFAULT_LIMIT, 100);
  assert.equal(EXPORT_MAX_LIMIT, 500);
  assert.equal(ACK_MAX_KEYS, 500);

  assert.equal(feedbackKvKey(TEST_ID), `inbox:${TEST_ID}`);
  assert.equal(feedbackIdFromKey(`inbox:${TEST_ID}`), TEST_ID);
  for (const badId of ["", "bad", "20261222-110000-ABC123", "../x", null, 1]) {
    assert.throws(() => feedbackKvKey(badId), /invalid_feedback_id/);
  }
  for (const badKey of [
    "",
    TEST_ID,
    `outbox:${TEST_ID}`,
    "inbox:",
    "inbox:../x",
    "inbox:20261222-110000-AB12CD",
    "inbox:20261222-110000-ab12cd/extra",
    null,
    1,
  ]) {
    assert.throws(() => feedbackIdFromKey(badKey), /invalid_feedback_key/);
  }
});


class FakeKv {
  constructor(entries = {}) {
    this.store = new Map(Object.entries(entries));
    this.putCalls = [];
    this.listCalls = [];
    this.deleteCalls = [];
  }
  async get(key) {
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

test("resolveFeedbackKv requires a full KV binding and resolveExportToken validates its secret", () => {
  const kv = new FakeKv();
  assert.equal(resolveFeedbackKv({ FEEDBACK_KV: kv }), kv);
  for (const env of [
    null,
    {},
    { FEEDBACK_KV: {} },
    { FEEDBACK_KV: { get() {}, put() {}, delete() {} } },
    { FEEDBACK_KV: { get: "nope", put() {}, delete() {}, list() {} } },
  ]) {
    assert.throws(() => resolveFeedbackKv(env), (error) => error instanceof ConfigurationError);
  }

  assert.equal(resolveExportToken({ FEEDBACK_EXPORT_TOKEN: "  export-secret  " }), "export-secret");
  for (const env of [
    null,
    {},
    { FEEDBACK_EXPORT_TOKEN: "" },
    { FEEDBACK_EXPORT_TOKEN: "   " },
    { FEEDBACK_EXPORT_TOKEN: "bad\ntoken" },
    { FEEDBACK_EXPORT_TOKEN: "bad\rtoken" },
    { FEEDBACK_EXPORT_TOKEN: 123 },
  ]) {
    assert.throws(() => resolveExportToken(env), (error) => error instanceof ConfigurationError);
  }
});

test("Bearer token parsing and export authorization reject missing and wrong credentials", async () => {
  assert.equal(extractBearerToken("Bearer abc.def"), "abc.def");
  assert.equal(extractBearerToken("bearer   abc"), "abc");
  assert.equal(extractBearerToken("Bearer\tabc"), "abc");
  for (const bad of [null, undefined, "", "Bearer", "Bearer ", "Basic abc", "Bearer a b", "Token abc", 123]) {
    assert.equal(extractBearerToken(bad), null);
  }

  assert.equal(await isExportAuthorized("Bearer export-secret", "export-secret"), true);
  assert.equal(await isExportAuthorized("bearer export-secret", "export-secret"), true);
  assert.equal(await isExportAuthorized("Bearer wrong-secret", "export-secret"), false);
  assert.equal(await isExportAuthorized("Bearer export-secret", "other"), false);
  assert.equal(await isExportAuthorized("Basic export-secret", "export-secret"), false);
  assert.equal(await isExportAuthorized(null, "export-secret"), false);
  assert.equal(await isExportAuthorized("Bearer export-secret", ""), false);
});

test("parseExportLimit accepts 1..500 and rejects everything else", () => {
  assert.equal(parseExportLimit(null), EXPORT_DEFAULT_LIMIT);
  assert.equal(parseExportLimit(undefined), EXPORT_DEFAULT_LIMIT);
  assert.equal(parseExportLimit("1"), 1);
  assert.equal(parseExportLimit("100"), 100);
  assert.equal(parseExportLimit("500"), EXPORT_MAX_LIMIT);
  for (const bad of ["0", "-1", "501", "9999", "1.5", "abc", "", " 1", "1 ", "1e2", "01", "+1", 1, 100]) {
    expectValidationError(() => parseExportLimit(bad), "invalid_limit");
  }
});

test("publishFeedbackToKv encrypts only validated fields and stores inbox:<id> with a 90-day TTL", async () => {
  const kv = new FakeKv();
  const key = await importFeedbackKey(TEST_KEY_B64);
  const feedback = validateFeedbackPayload(
    validPayload({
      uploader: "  测试用户\u0007  ",
      clientVersion: "1.2.0\n",
      modelVersion: "2026.12.1",
      document: `${JSON.stringify(validLine({ secret: "DO_NOT_STORE", app: "com.example", score: 0.25 }))}\n`,
    }),
  );
  let randomCalls = 0;
  const result = await publishFeedbackToKv({
    feedback,
    key,
    kv,
    now: FIXED_DATE,
    randomBytes: (length) => {
      randomCalls += 1;
      if (length === 3) return Uint8Array.of(0, 0, 3);
      if (length === 12) return new Uint8Array(12).fill(7);
      throw new Error(`unexpected random length ${length}`);
    },
  });

  assert.deepEqual(result, { ok: true, id: "20261222-110000-000003", accepted: 1 });
  assert.equal(randomCalls, 2);
  assert.equal(kv.putCalls.length, 1);
  const call = kv.putCalls[0];
  assert.equal(call.key, "inbox:20261222-110000-000003");
  assert.deepEqual(call.options, { expirationTtl: FEEDBACK_KV_TTL_SECONDS });
  assert.equal(typeof call.value, "string");
  assert.equal(kv.store.get(call.key), call.value);

  const envelope = JSON.parse(call.value);
  assert.deepEqual(Object.keys(envelope).sort(), ["alg", "data", "id", "iv", "v"]);
  assert.equal(envelope.v, 1);
  assert.equal(envelope.id, "20261222-110000-000003");
  assert.equal(envelope.alg, "A256GCM");
  assert.equal(base64ToBytes(envelope.iv).byteLength, 12);
  assert.equal(base64ToBytes(envelope.data).byteLength > 16, true);

  const plaintext = await decryptFeedback(envelope, key);
  assert.deepEqual(Object.keys(plaintext), [
    "schema",
    "uploader",
    "clientVersion",
    "modelVersion",
    "receivedAt",
    "lines",
  ]);
  assert.equal(plaintext.schema, "adeona-feedback-v1");
  assert.equal(plaintext.uploader, "测试用户");
  assert.equal(plaintext.clientVersion, "1.2.0");
  assert.equal(plaintext.modelVersion, "2026.12.1");
  assert.equal(plaintext.receivedAt, FIXED_ISO);
  assert.deepEqual(plaintext.lines, [
    { text: "这是一条漏拦广告", label: 1, source: "missed_ad", app: "com.example", score: 0.25 },
  ]);
  assert.equal(JSON.stringify(plaintext).includes("DO_NOT_STORE"), false);
  assert.equal(JSON.stringify(plaintext).includes("secret"), false);
  assert.equal(call.value.includes("DO_NOT_STORE"), false);
});

test("publishFeedbackToKv propagates storage failures and never accepts invalid payloads", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  const feedback = validateFeedbackPayload(validPayload());
  const kv = new FakeKv();
  kv.put = async () => {
    throw new Error("KV unavailable: DO_NOT_LEAK");
  };
  await assert.rejects(
    () => publishFeedbackToKv({ feedback, key, kv, now: FIXED_DATE }),
    /KV unavailable: DO_NOT_LEAK/,
  );
  await assert.rejects(() => publishFeedbackToKv({ feedback, key, kv: {}, now: FIXED_DATE }));
});

test("exportFeedback lists inbox: with the requested limit, returns valid objects and skips corrupt entries", async () => {
  const key = await importFeedbackKey(TEST_KEY_B64);
  const feedback = validateFeedbackPayload(validPayload());
  const idA = "20261222-110000-aaaaaa";
  const idB = "20261222-110001-bbbbbb";
  const envelopeA = await encryptFeedback({
    plaintext: buildPlaintext({ ...feedback, receivedAt: FIXED_ISO }),
    id: idA,
    key,
    iv: new Uint8Array(12).fill(1),
  });
  const envelopeB = await encryptFeedback({
    plaintext: buildPlaintext({ ...feedback, receivedAt: "2026-12-22T11:00:01.000Z" }),
    id: idB,
    key,
    iv: new Uint8Array(12).fill(2),
  });
  const kv = new FakeKv({
    [`inbox:${idB}`]: JSON.stringify(envelopeB),
    [`inbox:${idA}`]: JSON.stringify(envelopeA),
    "inbox:20261222-110002-cccccc": "{not json",
    "inbox:20261222-110003-dddddd": "[]",
    "inbox:20261222-110004-eeeeee": "null",
    "inbox:bad": JSON.stringify(envelopeA),
    "outbox:20261222-110005-ffffff": JSON.stringify(envelopeA),
  });

  const result = await exportFeedback({ kv, limit: 10 });
  assert.deepEqual(result.items.map((item) => item.key), [`inbox:${idA}`, `inbox:${idB}`]);
  assert.deepEqual(Object.keys(result.items[0]), ["key", "envelope"]);
  assert.equal(result.items[0].envelope.id, idA);
  assert.equal(result.items[1].envelope.id, idB);
  assert.deepEqual(kv.listCalls, [{ prefix: "inbox:", limit: 10 }]);
  assert.deepEqual(kv.deleteCalls, []);
  assert.equal(kv.store.size, 7);
  assert.deepEqual((await decryptFeedback(result.items[0].envelope, key)).lines, [validLine()]);

  const limited = await exportFeedback({ kv, limit: 1 });
  assert.deepEqual(limited.items.map((item) => item.key), [`inbox:${idA}`]);
  assert.deepEqual(kv.listCalls[1], { prefix: "inbox:", limit: 1 });
});

test("normalizeAckKeys requires strict {keys:[]}, dedupes in order, and rejects invalid keys", () => {
  const idOther = "20261222-110001-bbbbbb";
  assert.deepEqual(
    normalizeAckKeys({ keys: [`inbox:${TEST_ID}`, `inbox:${idOther}`, `inbox:${TEST_ID}`] }),
    [`inbox:${TEST_ID}`, `inbox:${idOther}`],
  );
  assert.deepEqual(normalizeAckKeys({ keys: [] }), []);

  for (const body of [null, undefined, [], {}, { keys: "x" }, { keys: null }, { keys: {} }]) {
    expectValidationError(() => normalizeAckKeys(body), "invalid_ack_body");
  }
  expectValidationError(
    () => normalizeAckKeys({ keys: Array(ACK_MAX_KEYS + 1).fill(`inbox:${TEST_ID}`) }),
    "invalid_ack_keys",
  );
  for (const key of [1, null, {}, "", TEST_ID, `outbox:${TEST_ID}`, "inbox:bad", `inbox:${TEST_ID}/x`]) {
    const code = typeof key === "string" ? "invalid_ack_key" : "invalid_ack_keys";
    expectValidationError(() => normalizeAckKeys({ keys: [key] }), code);
  }
});

test("ackFeedback deletes only requested unique keys, leaves others, and is idempotent", async () => {
  const idOther = "20261222-110001-bbbbbb";
  const kv = new FakeKv({
    [`inbox:${TEST_ID}`]: "envelope-a",
    [`inbox:${idOther}`]: "envelope-b",
    "outbox:not-an-inbox-key": "leave-me",
  });
  const first = await ackFeedback({
    kv,
    keys: [`inbox:${TEST_ID}`, `inbox:${TEST_ID}`, `inbox:${idOther}`],
  });
  assert.deepEqual(first, { ok: true, deleted: 2 });
  assert.equal(kv.store.has(`inbox:${TEST_ID}`), false);
  assert.equal(kv.store.has(`inbox:${idOther}`), false);
  assert.equal(kv.store.get("outbox:not-an-inbox-key"), "leave-me");
  assert.deepEqual(kv.deleteCalls, [`inbox:${TEST_ID}`, `inbox:${idOther}`]);

  const again = await ackFeedback({ kv, keys: [`inbox:${TEST_ID}`] });
  assert.deepEqual(again, { ok: true, deleted: 1 });
  assert.deepEqual(kv.deleteCalls, [`inbox:${TEST_ID}`, `inbox:${idOther}`, `inbox:${TEST_ID}`]);
  assert.equal(kv.store.get("outbox:not-an-inbox-key"), "leave-me");

  await assert.rejects(() => ackFeedback({ kv: {}, keys: [] }));
});

test("exported protocol limits remain fixed", () => {
  assert.equal(MAX_BODY_BYTES, 2 * 1024 * 1024);
  assert.equal(MAX_DOCUMENT_BYTES, 2 * 1024 * 1024);
  assert.equal(MAX_LINES, 2000);
  assert.equal(MAX_TEXT_CHARS, 4000);
  assert.equal(MAX_UPLOADER_CHARS, 32);
  assert.equal(FEEDBACK_KV_PREFIX, "inbox:");
  assert.equal(FEEDBACK_KV_TTL_SECONDS, 90 * 24 * 60 * 60);
  assert.equal(EXPORT_DEFAULT_LIMIT, 100);
  assert.equal(EXPORT_MAX_LIMIT, 500);
  assert.equal(ACK_MAX_KEYS, 500);
});
