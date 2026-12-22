/**
 * Pure-ish helpers for the ADeona feedback Worker.
 *
 * Everything in this file can be imported and tested under plain Node.js 20+:
 * WebCrypto, fetch, TextEncoder/TextDecoder and atob/btoa are all globals in
 * both Node.js and Cloudflare Workers. No Hono, no Node built-ins, no wrangler.
 */

export const FEEDBACK_SCHEMA = "adeona-feedback-v1";
export const FEEDBACK_AAD = "adeona-feedback-v1";
export const ENVELOPE_ALG = "A256GCM";

export const MAX_BODY_BYTES = 2 * 1024 * 1024;
export const MAX_DOCUMENT_BYTES = 2 * 1024 * 1024;
export const MAX_LINES = 2000;
export const MAX_TEXT_CHARS = 4000;
export const MAX_UPLOADER_CHARS = 32;
export const MAX_META_CHARS = 64;
export const MAX_OPTIONAL_LINE_STRING_CHARS = 256;
export const MAX_MODEL_VERSION_CHARS = 64;
export const ANONYMOUS_UPLOADER = "匿名";

/** Cloudflare KV storage contract. Inbox envelopes expire after 90 days. */
export const FEEDBACK_KV_PREFIX = "inbox:";
export const FEEDBACK_KV_TTL_SECONDS = 90 * 24 * 60 * 60;
export const EXPORT_DEFAULT_LIMIT = 100;
export const EXPORT_MAX_LIMIT = 500;
export const ACK_MAX_KEYS = 500;

const AES_KEY_BYTES = 32;
const IV_BYTES = 12;
const GCM_TAG_BYTES = 16;

const utf8Encoder = new TextEncoder();
const utf8Decoder = new TextDecoder("utf-8", { fatal: true });

/** Validation/request errors that are safe to expose as `{ok:false,error:<code>}`. */
export class ValidationError extends Error {
  constructor(code, status = 400) {
    super(code);
    this.name = "ValidationError";
    this.code = code;
    this.status = status;
  }
}

/** Missing or invalid Worker configuration; details must not leak to clients. */
export class ConfigurationError extends Error {
  constructor(code = "server_misconfigured") {
    super(code);
    this.name = "ConfigurationError";
    this.code = code;
  }
}

/**
 * Control characters (Cc), line/paragraph separators (Zl/Zp) and bidi
 * overrides/isolates plus BOM. ZWJ/ZWNJ (used by emoji sequences and some
 * scripts) are deliberately kept.
 */
const CONTROL_OR_BIDI = /[\p{Cc}\p{Zl}\p{Zp}\u200E\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/gu;

/** Number of Unicode code points (surrogate pairs count as 1). */
export function charCount(value) {
  let count = 0;
  for (const _ of value) count += 1;
  return count;
}

/** Truncate to at most `maxChars` Unicode code points (never splits a pair). */
export function sliceChars(value, maxChars) {
  const chars = Array.from(value);
  return chars.length <= maxChars ? value : chars.slice(0, maxChars).join("");
}

function stripControlsAndTrim(value) {
  return value.replace(CONTROL_OR_BIDI, "").trim();
}

/**
 * uploader: trim, strip control/bidi characters, empty -> "匿名", <= 32
 * Unicode code points.
 */
export function normalizeUploader(value) {
  if (typeof value !== "string") return ANONYMOUS_UPLOADER;
  const cleaned = stripControlsAndTrim(value);
  if (cleaned.length === 0) return ANONYMOUS_UPLOADER;
  const truncated = sliceChars(cleaned, MAX_UPLOADER_CHARS).trim();
  return truncated.length === 0 ? ANONYMOUS_UPLOADER : truncated;
}

/** clientVersion/modelVersion: trim, strip controls, <= 64 code points. */
export function normalizeMeta(value) {
  if (typeof value !== "string") return "";
  return sliceChars(stripControlsAndTrim(value), MAX_META_CHARS);
}

function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function hasOwn(obj, key) {
  return Object.prototype.hasOwnProperty.call(obj, key);
}

function normalizeOptionalMeta(payload, key) {
  if (!hasOwn(payload, key) || payload[key] === undefined) return "";
  if (typeof payload[key] !== "string") {
    throw new ValidationError(`invalid_${key}`);
  }
  return normalizeMeta(payload[key]);
}

function copyOptionalString(obj, out, key, maxChars) {
  if (!hasOwn(obj, key) || obj[key] === undefined) return;
  const value = obj[key];
  if (typeof value !== "string" || charCount(value) > maxChars) {
    throw new ValidationError("invalid_line_field");
  }
  out[key] = value;
}

function copyOptionalFiniteNumber(obj, out, key) {
  if (!hasOwn(obj, key) || obj[key] === undefined) return;
  const value = obj[key];
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new ValidationError("invalid_line_field");
  }
  if (key === "score" && (value < 0 || value > 1)) {
    throw new ValidationError("invalid_line_field");
  }
  out[key] = value;
}

/**
 * Validate one feedback line and return a NEW object containing only
 * whitelisted fields. Unknown fields (prompts, titles, device ids, etc.) are
 * dropped rather than rejected or forwarded.
 *
 * Required: text (non-empty, <= 4000 code points), source + label in one of
 * the three marked categories:
 *   - source === "missed_ad" && label === 1 (missed ad);
 *   - source === "feedback"  && label === 0 (false positive);
 *   - source === "feedback"  && label === 1 (correct block).
 * Label must be a JSON integer (booleans, strings and fractional numbers are
 * rejected). Optional known fields: app, package, score, timestamp,
 * model_version, notification_id.
 */
export function normalizeLine(input) {
  if (!isRecord(input)) throw new ValidationError("invalid_line");

  const source = input.source;
  if (source !== "missed_ad" && source !== "feedback") {
    throw new ValidationError("invalid_source");
  }
  const label = input.label;
  const labelAllowed =
    typeof label === "number" &&
    Number.isInteger(label) &&
    (source === "missed_ad" ? label === 1 : label === 0 || label === 1);
  if (!labelAllowed) throw new ValidationError("invalid_label");
  if (typeof input.text !== "string" || input.text.trim().length === 0) {
    throw new ValidationError("invalid_text");
  }
  if (charCount(input.text) > MAX_TEXT_CHARS) {
    throw new ValidationError("text_too_long");
  }

  const out = {
    text: input.text,
    label,
    source,
  };

  copyOptionalString(input, out, "app", MAX_OPTIONAL_LINE_STRING_CHARS);
  copyOptionalString(input, out, "package", MAX_OPTIONAL_LINE_STRING_CHARS);
  copyOptionalFiniteNumber(input, out, "score");
  copyOptionalFiniteNumber(input, out, "timestamp");
  copyOptionalString(input, out, "model_version", MAX_MODEL_VERSION_CHARS);
  copyOptionalFiniteNumber(input, out, "notification_id");

  return out;
}

function byteLength(text) {
  return utf8Encoder.encode(text).byteLength;
}

/**
 * Parse an entire JSONL document. The document is accepted only when EVERY
 * non-empty line is a valid, marked feedback line (missed_ad label=1,
 * feedback label=0/1). Any bad/mixed line rejects the whole document (400).
 * A trailing newline (and trailing blank lines) is harmless; blank lines
 * between records are rejected.
 */
export function parseFeedbackDocument(document) {
  if (typeof document !== "string") {
    throw new ValidationError("invalid_document");
  }
  if (byteLength(document) > MAX_DOCUMENT_BYTES) {
    throw new ValidationError("document_too_large", 413);
  }

  const normalized = document.replace(/\r\n/g, "\n");
  const rawLines = normalized.split("\n");
  while (rawLines.length > 0 && rawLines[rawLines.length - 1].trim() === "") {
    rawLines.pop();
  }
  if (rawLines.length === 0) throw new ValidationError("empty_document");
  if (rawLines.length > MAX_LINES) throw new ValidationError("too_many_lines");

  return rawLines.map((rawLine, index) => {
    if (rawLine.trim() === "") {
      throw new ValidationError("invalid_line_blank");
    }
    let parsed;
    try {
      parsed = JSON.parse(rawLine);
    } catch {
      throw new ValidationError("invalid_line_json");
    }
    try {
      return normalizeLine(parsed);
    } catch (error) {
      if (error instanceof ValidationError) {
        // Error codes stay stable; the message never includes user text.
        throw new ValidationError(error.code);
      }
      throw new ValidationError("invalid_line");
    }
  });
}

/**
 * Validate the top-level POST /v1/feedback JSON body.
 * Returns only { uploader, clientVersion, modelVersion, lines }.
 */
export function validateFeedbackPayload(payload) {
  if (!isRecord(payload)) throw new ValidationError("invalid_payload");
  if (payload.schema !== FEEDBACK_SCHEMA) throw new ValidationError("schema_mismatch");
  if (payload.consent !== true) throw new ValidationError("consent_required");

  if (hasOwn(payload, "uploader") && payload.uploader !== undefined && typeof payload.uploader !== "string") {
    throw new ValidationError("invalid_uploader");
  }
  const uploader = normalizeUploader(payload.uploader);
  const clientVersion = normalizeOptionalMeta(payload, "clientVersion");
  const modelVersion = normalizeOptionalMeta(payload, "modelVersion");
  if (typeof payload.document !== "string") {
    throw new ValidationError("invalid_document");
  }
  const lines = parseFeedbackDocument(payload.document);

  return { uploader, clientVersion, modelVersion, lines };
}

/**
 * Build the plaintext that is encrypted. Re-normalizes every line, so even
 * direct callers cannot smuggle unknown fields into the ciphertext.
 */
export function buildPlaintext({
  uploader,
  clientVersion = "",
  modelVersion = "",
  receivedAt,
  lines,
}) {
  if (typeof receivedAt !== "string" || receivedAt.length === 0) {
    throw new ValidationError("invalid_received_at");
  }
  if (!Array.isArray(lines) || lines.length === 0) {
    throw new ValidationError("empty_document");
  }
  if (lines.length > MAX_LINES) throw new ValidationError("too_many_lines");

  return {
    schema: FEEDBACK_SCHEMA,
    uploader: normalizeUploader(uploader),
    clientVersion: normalizeMeta(clientVersion),
    modelVersion: normalizeMeta(modelVersion),
    receivedAt,
    lines: lines.map((line) => normalizeLine(line)),
  };
}

// ---------------------------------------------------------------------------
// IDs
// ---------------------------------------------------------------------------

export const FEEDBACK_ID_RE = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})-([0-9a-f]{6})$/;

function pad(number, width = 2) {
  return String(number).padStart(width, "0");
}

/** Convert exactly 3 bytes to the 6 lowercase hex characters used by an id. */
export function randomHexFromBytes(bytes) {
  if (!(bytes instanceof Uint8Array) || bytes.byteLength !== 3) {
    throw new Error("random_bytes_must_be_3");
  }
  let hex = "";
  for (const byte of bytes) hex += byte.toString(16).padStart(2, "0");
  return hex;
}

/** UTC id: yyyyMMdd-HHmmss-abcdef. */
export function feedbackIdForDate(date, randomHex) {
  if (!(date instanceof Date) || Number.isNaN(date.getTime())) {
    throw new Error("invalid_date");
  }
  if (typeof randomHex !== "string" || !/^[0-9a-f]{6}$/.test(randomHex)) {
    throw new Error("invalid_random_hex");
  }
  return (
    `${pad(date.getUTCFullYear(), 4)}${pad(date.getUTCMonth() + 1)}${pad(date.getUTCDate())}` +
    `-${pad(date.getUTCHours())}${pad(date.getUTCMinutes())}${pad(date.getUTCSeconds())}` +
    `-${randomHex}`
  );
}

export function secureRandomBytes(length) {
  if (!globalThis.crypto || typeof globalThis.crypto.getRandomValues !== "function") {
    throw new Error("crypto_get_random_values_unavailable");
  }
  const bytes = new Uint8Array(length);
  globalThis.crypto.getRandomValues(bytes);
  return bytes;
}

/** Generate an id, using an injectable random source for tests. */
export function createFeedbackId(date, randomBytes = secureRandomBytes) {
  const bytes = randomBytes(3);
  return feedbackIdForDate(date, randomHexFromBytes(bytes));
}

// ---------------------------------------------------------------------------
// Base64, keys and AES-256-GCM envelopes
// ---------------------------------------------------------------------------

export function bytesToBase64(bytes) {
  if (!(bytes instanceof Uint8Array)) throw new Error("invalid_bytes");
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.byteLength; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

const BASE64_RE = /^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/;

export function base64ToBytes(text) {
  if (
    typeof text !== "string" ||
    text.length % 4 !== 0 ||
    !BASE64_RE.test(text)
  ) {
    throw new Error("invalid_base64");
  }
  const binary = atob(text);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

/** Import the base64 32-byte FEEDBACK_AES_KEY as a non-extractable AES-GCM key. */
export async function importFeedbackKey(base64Key) {
  if (typeof base64Key !== "string") throw new ConfigurationError();
  let raw;
  try {
    raw = base64ToBytes(base64Key.trim());
  } catch {
    throw new ConfigurationError();
  }
  if (raw.byteLength !== AES_KEY_BYTES) throw new ConfigurationError();
  return globalThis.crypto.subtle.importKey(
    "raw",
    raw,
    { name: "AES-GCM" },
    false,
    ["encrypt", "decrypt"],
  );
}

function assertEnvelopeId(id) {
  if (
    typeof id !== "string" ||
    id.length === 0 ||
    id.length > 128 ||
    /[\p{Cc}\p{Zl}\p{Zp}]/u.test(id)
  ) {
    throw new Error("invalid_feedback_id");
  }
}

function normalizeIv(iv) {
  if (!(iv instanceof Uint8Array) || iv.byteLength !== IV_BYTES) {
    throw new Error("iv_must_be_12_bytes");
  }
  return new Uint8Array(iv);
}

/**
 * Encrypt an object/string and return the wire envelope:
 *   { v: 1, id, alg: "A256GCM", iv: base64(12B), data: base64(ciphertext||tag) }
 * AAD is always UTF-8("adeona-feedback-v1") unless overridden (tests only).
 *
 * `iv` is injectable for known-answer tests; production callers omit it.
 */
export async function encryptFeedback({
  plaintext,
  id,
  key,
  iv,
  aad = FEEDBACK_AAD,
}) {
  assertEnvelopeId(id);
  const ivBytes = iv === undefined ? secureRandomBytes(IV_BYTES) : normalizeIv(iv);
  const plaintextBytes =
    typeof plaintext === "string"
      ? utf8Encoder.encode(plaintext)
      : utf8Encoder.encode(JSON.stringify(plaintext));

  const encrypted = await globalThis.crypto.subtle.encrypt(
    {
      name: "AES-GCM",
      iv: ivBytes,
      additionalData: utf8Encoder.encode(aad),
      tagLength: 128,
    },
    key,
    plaintextBytes,
  );
  const ciphertextAndTag = new Uint8Array(encrypted);
  if (ciphertextAndTag.byteLength < GCM_TAG_BYTES) {
    throw new Error("encryption_failed");
  }

  return {
    v: 1,
    id,
    alg: ENVELOPE_ALG,
    iv: bytesToBase64(ivBytes),
    data: bytesToBase64(ciphertextAndTag),
  };
}

function assertEnvelope(envelope) {
  if (!isRecord(envelope)) throw new Error("invalid_envelope");
  if (envelope.v !== 1) throw new Error("invalid_envelope_version");
  if (envelope.alg !== ENVELOPE_ALG) throw new Error("invalid_envelope_alg");
  if (typeof envelope.id !== "string" || envelope.id.length === 0) {
    throw new Error("invalid_envelope_id");
  }
  if (typeof envelope.iv !== "string" || typeof envelope.data !== "string") {
    throw new Error("invalid_envelope_fields");
  }
}

/**
 * Inverse of encryptFeedback. Accepts the raw GCM ciphertext||tag in
 * envelope.data, verifies the AAD, and parses UTF-8 JSON.
 */
export async function decryptFeedback(envelope, key, { aad = FEEDBACK_AAD } = {}) {
  assertEnvelope(envelope);
  const iv = base64ToBytes(envelope.iv);
  if (iv.byteLength !== IV_BYTES) throw new Error("iv_must_be_12_bytes");
  const data = base64ToBytes(envelope.data);
  if (data.byteLength < GCM_TAG_BYTES) throw new Error("ciphertext_too_short");

  const decrypted = await globalThis.crypto.subtle.decrypt(
    {
      name: "AES-GCM",
      iv,
      additionalData: utf8Encoder.encode(aad),
      tagLength: 128,
    },
    key,
    data,
  );
  return JSON.parse(utf8Decoder.decode(new Uint8Array(decrypted)));
}

// ---------------------------------------------------------------------------
// Cloudflare KV storage, export and acknowledgement
// ---------------------------------------------------------------------------

/** KV key for an envelope: inbox:<id>. */
export function feedbackKvKey(id) {
  if (typeof id !== "string" || !FEEDBACK_ID_RE.test(id)) {
    throw new Error("invalid_feedback_id");
  }
  return `${FEEDBACK_KV_PREFIX}${id}`;
}

/** Parse inbox:<yyyyMMdd-HHmmss-xxxxxx> and return the id. */
export function feedbackIdFromKey(key) {
  if (typeof key !== "string" || !key.startsWith(FEEDBACK_KV_PREFIX)) {
    throw new Error("invalid_feedback_key");
  }
  const id = key.slice(FEEDBACK_KV_PREFIX.length);
  if (!FEEDBACK_ID_RE.test(id)) throw new Error("invalid_feedback_key");
  return id;
}

/** Resolve the KV binding; throws ConfigurationError when missing/malformed. */
export function resolveFeedbackKv(env) {
  if (!isRecord(env)) throw new ConfigurationError();
  const kv = env.FEEDBACK_KV;
  if (
    !kv ||
    typeof kv.get !== "function" ||
    typeof kv.put !== "function" ||
    typeof kv.delete !== "function" ||
    typeof kv.list !== "function"
  ) {
    throw new ConfigurationError();
  }
  return kv;
}

/** Resolve the export/ack bearer token; throws ConfigurationError when missing. */
export function resolveExportToken(env) {
  if (!isRecord(env)) throw new ConfigurationError();
  const token = typeof env.FEEDBACK_EXPORT_TOKEN === "string"
    ? env.FEEDBACK_EXPORT_TOKEN.trim()
    : "";
  if (token.length === 0 || /[\r\n]/.test(token)) throw new ConfigurationError();
  return token;
}

/** Extract the token from an `Authorization: Bearer <token>` header. */
export function extractBearerToken(authorizationHeader) {
  if (typeof authorizationHeader !== "string") return null;
  const match = /^Bearer[ \t]+(\S+)$/i.exec(authorizationHeader.trim());
  return match ? match[1] : null;
}

/**
 * Constant-time bearer-token check. Both values are hashed first so the
 * comparison loop never depends on input length.
 */
export async function isExportAuthorized(authorizationHeader, expectedToken) {
  const provided = extractBearerToken(authorizationHeader);
  if (provided === null || typeof expectedToken !== "string" || expectedToken.length === 0) {
    return false;
  }
  const digest = async (value) => new Uint8Array(
    await globalThis.crypto.subtle.digest("SHA-256", utf8Encoder.encode(value)),
  );
  const [a, b] = await Promise.all([digest(provided), digest(expectedToken)]);
  let diff = 0;
  for (let i = 0; i < a.byteLength; i += 1) diff |= a[i] ^ b[i];
  return diff === 0;
}

/** Parse ?limit=N for GET /v1/export (absent => EXPORT_DEFAULT_LIMIT). */
export function parseExportLimit(raw) {
  if (raw === null || raw === undefined) return EXPORT_DEFAULT_LIMIT;
  if (typeof raw !== "string" || !/^[1-9][0-9]*$/.test(raw)) {
    throw new ValidationError("invalid_limit");
  }
  const limit = Number(raw);
  if (!Number.isSafeInteger(limit) || limit > EXPORT_MAX_LIMIT) {
    throw new ValidationError("invalid_limit");
  }
  return limit;
}

/** Validate `{keys:[...]}` for POST /v1/ack and dedupe while preserving order. */
export function normalizeAckKeys(body) {
  if (!isRecord(body) || !Array.isArray(body.keys)) {
    throw new ValidationError("invalid_ack_body");
  }
  if (body.keys.length > ACK_MAX_KEYS) {
    throw new ValidationError("invalid_ack_keys");
  }
  const keys = [];
  const seen = new Set();
  for (const key of body.keys) {
    if (typeof key !== "string") {
      throw new ValidationError("invalid_ack_keys");
    }
    try {
      feedbackIdFromKey(key);
    } catch {
      throw new ValidationError("invalid_ack_key");
    }
    if (!seen.has(key)) {
      seen.add(key);
      keys.push(key);
    }
  }
  return keys;
}

/**
 * Export up to `limit` encrypted inbox envelopes. Keys are returned in the
 * lexicographic order supplied by KV.list; malformed/missing values are
 * skipped and left in KV for quarantine/TTL handling.
 */
export async function exportFeedback({ kv, limit = EXPORT_DEFAULT_LIMIT }) {
  if (
    !kv ||
    typeof kv.list !== "function" ||
    typeof kv.get !== "function"
  ) {
    throw new ConfigurationError();
  }
  const listed = await kv.list({ prefix: FEEDBACK_KV_PREFIX, limit });
  const entries = Array.isArray(listed?.keys) ? listed.keys : [];
  const items = [];
  for (const entry of entries) {
    const key = entry?.name;
    if (typeof key !== "string") continue;
    try {
      feedbackIdFromKey(key);
    } catch {
      continue;
    }
    const raw = await kv.get(key);
    if (typeof raw !== "string") continue;
    let envelope;
    try {
      envelope = JSON.parse(raw);
    } catch {
      continue;
    }
    if (!isRecord(envelope)) continue;
    items.push({ key, envelope });
  }
  return { items };
}

/** Delete the given unique inbox keys. Deleting absent keys is idempotent. */
export async function ackFeedback({ kv, keys }) {
  if (!kv || typeof kv.delete !== "function") throw new ConfigurationError();
  const normalized = normalizeAckKeys({ keys });
  for (const key of normalized) {
    await kv.delete(key);
  }
  return { ok: true, deleted: normalized.length };
}

function normalizeNow(now) {
  const date = now === undefined ? new Date() : now;
  if (!(date instanceof Date) || Number.isNaN(date.getTime())) {
    throw new Error("invalid_now");
  }
  return date;
}

/**
 * Encrypt one validated feedback batch and store it in Cloudflare KV under
 * inbox:<id> with a 90-day TTL. No plaintext or extra fields leave the Worker.
 */
export async function publishFeedbackToKv({
  feedback,
  key,
  kv,
  now,
  randomBytes = secureRandomBytes,
}) {
  if (!kv || typeof kv.put !== "function") {
    throw new ConfigurationError();
  }
  const receivedAt = normalizeNow(now).toISOString();
  const plaintext = buildPlaintext({ ...feedback, receivedAt });
  const id = createFeedbackId(new Date(receivedAt), randomBytes);
  const iv = randomBytes(IV_BYTES);
  const envelope = await encryptFeedback({ plaintext, id, key, iv });
  const kvKey = feedbackKvKey(id);
  await kv.put(kvKey, JSON.stringify(envelope), {
    expirationTtl: FEEDBACK_KV_TTL_SECONDS,
  });
  return { ok: true, id, accepted: plaintext.lines.length };
}
