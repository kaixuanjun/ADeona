import {
  MAX_BODY_BYTES,
  ValidationError,
  importFeedbackKey,
  resolveGithubConfig,
  secureRandomBytes,
  validateFeedbackPayload,
  publishFeedback,
} from "./lib.js";

const utf8Decoder = new TextDecoder("utf-8", { fatal: true });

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
    text = utf8Decoder.decode(bytes);
  } catch {
    return { ok: false, status: 400, code: "invalid_utf8" };
  }

  try {
    return { ok: true, value: JSON.parse(text) };
  } catch {
    return { ok: false, status: 400, code: "invalid_json" };
  }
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

  let github;
  let key;
  try {
    github = resolveGithubConfig(env);
    key = await importFeedbackKey(env?.FEEDBACK_AES_KEY);
  } catch {
    // Missing/invalid secrets: never echo env values or stack traces.
    return errorResponse(500, "server_misconfigured");
  }

  let result;
  try {
    result = await publishFeedback({
      feedback,
      key,
      github,
      now: deps.now,
      randomBytes: deps.randomBytes ?? secureRandomBytes,
      fetchImpl: deps.fetchImpl ?? globalThis.fetch.bind(globalThis),
    });
  } catch {
    // Includes crypto/random failures. No user text or upstream response in logs.
    return errorResponse(500, "internal_error");
  }

  if (!result.ok) return errorResponse(result.status, result.code);
  return jsonResponse({ ok: true, id: result.id, accepted: result.accepted }, 200);
}

/**
 * Worker-compatible request handler. The third argument exists only so tests
 * can inject a fixed clock, deterministic randomness and a mock fetch.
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
