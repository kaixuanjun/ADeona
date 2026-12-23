import {
  MAX_BODY_BYTES,
  ValidationError,
  ackFeedback,
  exportFeedback,
  importFeedbackKey,
  isExportAuthorized,
  normalizeAckKeys,
  parseExportLimit,
  publishFeedbackToKv,
  resolveExportToken,
  resolveFeedbackKv,
  secureRandomBytes,
  validateFeedbackPayload,
} from "./lib.js";

const requestUtf8Decoder = new TextDecoder("utf-8", { fatal: true });

function jsonResponse(body, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      ...extraHeaders,
    },
  });
}

function errorResponse(status, code, extraHeaders = {}) {
  return jsonResponse({ ok: false, error: code }, status, extraHeaders);
}

function methodNotAllowed(allow) {
  return errorResponse(405, "method_not_allowed", { Allow: allow });
}

async function readJsonBody(request) {
  const declaredLength = request.headers.get("content-length");
  if (declaredLength !== null && /^\d+$/.test(declaredLength.trim())) {
    if (Number(declaredLength.trim()) > MAX_BODY_BYTES) {
      return { ok: false, status: 413, code: "request_too_large" };
    }
  }

  let bytes;
  try {
    bytes = new Uint8Array(await request.arrayBuffer());
  } catch {
    return { ok: false, status: 400, code: "invalid_body" };
  }
  if (bytes.byteLength > MAX_BODY_BYTES) {
    return { ok: false, status: 413, code: "request_too_large" };
  }

  let text;
  try {
    text = requestUtf8Decoder.decode(bytes);
  } catch {
    return { ok: false, status: 400, code: "invalid_utf8" };
  }

  try {
    return { ok: true, value: JSON.parse(text) };
  } catch {
    return { ok: false, status: 400, code: "invalid_json" };
  }
}

/** Verify the export/ack bearer token. Configuration errors never echo values. */
async function authorizeExport(request, env) {
  let expected;
  try {
    expected = resolveExportToken(env);
  } catch {
    return { response: errorResponse(500, "server_misconfigured") };
  }
  const authorized = await isExportAuthorized(
    request.headers.get("authorization"),
    expected,
  );
  if (!authorized) {
    return {
      response: errorResponse(401, "unauthorized", { "WWW-Authenticate": "Bearer" }),
    };
  }
  return { ok: true };
}

async function handleFeedback(request, env, deps) {
  const parsedBody = await readJsonBody(request);
  if (!parsedBody.ok) return errorResponse(parsedBody.status, parsedBody.code);

  let feedback;
  try {
    feedback = validateFeedbackPayload(parsedBody.value);
  } catch (error) {
    if (error instanceof ValidationError) return errorResponse(error.status, error.code);
    return errorResponse(400, "invalid_request");
  }

  let kv;
  let key;
  try {
    kv = resolveFeedbackKv(env);
    key = await importFeedbackKey(env?.FEEDBACK_AES_KEY);
  } catch {
    // Missing/invalid secret or KV binding: never echo env values or stack traces.
    return errorResponse(500, "server_misconfigured");
  }

  let result;
  try {
    result = await publishFeedbackToKv({
      feedback,
      key,
      kv,
      now: deps.now,
      randomBytes: deps.randomBytes ?? secureRandomBytes,
    });
  } catch {
    // Includes crypto/random/KV failures. No user text or upstream response is logged.
    return errorResponse(500, "storage_error");
  }

  return jsonResponse({ ok: true, id: result.id, accepted: result.accepted }, 200);
}

async function handleExport(request, env, url) {
  const auth = await authorizeExport(request, env);
  if (!auth.ok) return auth.response;

  let kv;
  let limit;
  try {
    kv = resolveFeedbackKv(env);
  } catch {
    return errorResponse(500, "server_misconfigured");
  }
  try {
    limit = parseExportLimit(url.searchParams.get("limit"));
  } catch (error) {
    if (error instanceof ValidationError) return errorResponse(error.status, error.code);
    return errorResponse(400, "invalid_limit");
  }

  try {
    const result = await exportFeedback({ kv, limit });
    return jsonResponse({ items: result.items }, 200);
  } catch {
    return errorResponse(500, "storage_error");
  }
}

async function handleAck(request, env) {
  const auth = await authorizeExport(request, env);
  if (!auth.ok) return auth.response;

  let kv;
  try {
    kv = resolveFeedbackKv(env);
  } catch {
    return errorResponse(500, "server_misconfigured");
  }

  const parsedBody = await readJsonBody(request);
  if (!parsedBody.ok) return errorResponse(parsedBody.status, parsedBody.code);

  let keys;
  try {
    keys = normalizeAckKeys(parsedBody.value);
  } catch (error) {
    if (error instanceof ValidationError) return errorResponse(error.status, error.code);
    return errorResponse(400, "invalid_ack_body");
  }

  try {
    const result = await ackFeedback({ kv, keys });
    return jsonResponse({ ok: true, deleted: result.deleted }, 200);
  } catch (error) {
    if (error instanceof ValidationError) return errorResponse(error.status, error.code);
    return errorResponse(500, "storage_error");
  }
}

const UPDATE_FILES = new Set(["config.json", "model.json", "client.json"]);
const UPDATE_MODEL_ASSETS = new Set([
  "ad_classifier.onnx",
  "vocab.json",
  "model_meta.json",
]);
const UPDATE_TAG_RE = /^(?:model|client)-v\d+\.\d+\.\d+$/;
const UPDATE_CLIENT_ASSET_RE = /^ADeona-v\d+\.\d+\.\d+\.apk$/;

/**
 * Proxy allowlisted release assets through Pages. Domestic users often cannot
 * reach GitHub release downloads directly; serving the bytes from the same
 * Pages origin as the manifests keeps in-app updates usable. Only the fixed
 * model filenames and APK naming pattern are accepted, and the stream is
 * passed through without buffering the whole APK in worker memory.
 */
async function handleUpdateAsset(request, tag, name, deps) {
  if (!UPDATE_TAG_RE.test(tag)) return errorResponse(404, "not_found");
  const isModel = tag.startsWith("model-");
  if (isModel ? !UPDATE_MODEL_ASSETS.has(name) : !UPDATE_CLIENT_ASSET_RE.test(name)) {
    return errorResponse(404, "not_found");
  }
  if (!isModel) {
    const tagVersion = tag.slice("client-v".length);
    if (name !== `ADeona-v${tagVersion}.apk`) return errorResponse(404, "not_found");
  }

  const fetchImpl = deps.fetchImpl ?? fetch;
  const target = `https://github.com/kaixuanjun/ADeona/releases/download/${tag}/${name}`;
  try {
    const upstream = await fetchImpl(target, {
      headers: { "User-Agent": "ADeona-Update-Proxy", "Accept": "application/octet-stream" },
      cf: { cacheTtl: 0, cacheEverything: false },
    });
    if (!upstream.ok) return errorResponse(502, "upstream_unavailable");
    const contentType = name.endsWith(".apk")
      ? "application/vnd.android.package-archive"
      : name.endsWith(".json")
        ? "application/json; charset=utf-8"
        : "application/octet-stream";
    return new Response(upstream.body, {
      status: 200,
      headers: {
        "Content-Type": contentType,
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch {
    return errorResponse(502, "upstream_unavailable");
  }
}

/**
 * Serve the small update manifests with no edge caching. jsDelivr's `@main`
 * branch cache can keep stale manifests for hours after a release, which
 * breaks in-app update discovery; proxying a tiny allowlist straight from
 * GitHub avoids that cache. deps.fetch exists for tests only.
 */
async function handleUpdateManifest(request, url, deps) {
  const file = url.pathname.startsWith("/update/") ? url.pathname.slice("/update/".length) : "";
  if (!UPDATE_FILES.has(file)) return errorResponse(404, "not_found");
  const fetchImpl = deps.fetchImpl ?? fetch;
  const cacheBust = Date.now();
  const targets = [
    `https://raw.githubusercontent.com/kaixuanjun/ADeona/main/update/${file}?t=${cacheBust}`,
    `https://cdn.jsdelivr.net/gh/kaixuanjun/ADeona@main/update/${file}`,
  ];
  for (const target of targets) {
    try {
      const upstream = await fetchImpl(target, {
        headers: { "User-Agent": "ADeona-Update-Proxy", "Cache-Control": "no-store" },
        cf: { cacheTtl: 0, cacheEverything: false },
      });
      if (!upstream.ok) continue;
      const text = await upstream.text();
      try {
        JSON.parse(text);
      } catch {
        continue;
      }
      return new Response(text, {
        status: 200,
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          "Cache-Control": "no-store",
          "X-Content-Type-Options": "nosniff",
        },
      });
    } catch {
      // Try the next upstream; never echo upstream errors or URLs.
    }
  }
  return errorResponse(502, "upstream_unavailable");
}

/**
 * Worker-compatible request handler. The third argument exists only so tests
 * can inject a fixed clock and deterministic randomness.
 */
export async function handleRequest(request, env, deps = {}) {
  try {
    let url;
    try {
      url = new URL(request.url);
    } catch {
      return errorResponse(400, "invalid_url");
    }

    if (url.pathname === "/health") {
      if (request.method !== "GET") return methodNotAllowed("GET");
      return jsonResponse({ ok: true }, 200);
    }

    if (url.pathname === "/v1/feedback") {
      if (request.method !== "POST") return methodNotAllowed("POST");
      return await handleFeedback(request, env, deps);
    }

    if (url.pathname === "/v1/export") {
      if (request.method !== "GET") return methodNotAllowed("GET");
      return await handleExport(request, env, url);
    }

    if (url.pathname === "/v1/ack") {
      if (request.method !== "POST") return methodNotAllowed("POST");
      return await handleAck(request, env);
    }

    if (url.pathname.startsWith("/update/")) {
      if (request.method !== "GET") return methodNotAllowed("GET");
      const assetMatch = url.pathname.match(/^\/update\/assets\/([^/]+)\/([^/]+)$/);
      if (assetMatch) {
        return await handleUpdateAsset(request, assetMatch[1], assetMatch[2], deps);
      }
      return await handleUpdateManifest(request, url, deps);
    }

    return errorResponse(404, "not_found");
  } catch {
    return errorResponse(500, "internal_error");
  }
}

export default {
  async fetch(request, env) {
    return handleRequest(request, env);
  },
};
