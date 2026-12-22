#!/usr/bin/env node
// Builds the self-contained Cloudflare Pages advanced-mode bundle.
// Pages accepts one `_worker.js` module in the output directory; keeping the
// source split between `src/lib.js` and `src/index.js` makes the logic easy to
// unit test with Node, so this script concatenates them after removing the
// module-only import/export syntax. Only these two local files are supported.
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const OUT_DIR = path.join(ROOT, "dist");
const LIB_PATH = path.join(ROOT, "src", "lib.js");
const INDEX_PATH = path.join(ROOT, "src", "index.js");

function stripExports(source) {
  return source.replace(
    /^export\s+(?=(?:const|let|var|async\s+function|function|class)\b)/gm,
    "",
  );
}

function stripLibImport(source) {
  const stripped = source.replace(
    /^import\s+\{[\s\S]*?\}\s+from\s+["']\.\/lib\.js["'];?\s*\n?/m,
    "",
  );
  if (stripped === source) {
    throw new Error("src/index.js no longer has the expected ./lib.js import block");
  }
  return stripped;
}

async function main() {
  const lib = stripExports(await readFile(LIB_PATH, "utf8"));
  const index = stripExports(stripLibImport(await readFile(INDEX_PATH, "utf8")));

  if (/^\s*import\s/m.test(lib) || /^\s*import\s/m.test(index)) {
    throw new Error("unexpected import statement remained in the Pages bundle");
  }
  if (/\bfrom\s+["']\.\/lib\.js["']/.test(index)) {
    throw new Error("unresolved ./lib.js import remained in the Pages bundle");
  }
  if (!/export\s+default\s*\{/.test(index)) {
    throw new Error("default Worker export is missing from src/index.js");
  }

  const bundle = [
    "// GENERATED FILE - do not edit. Run `npm run build:pages` instead.",
    "// Source: src/lib.js + src/index.js (Cloudflare Pages advanced mode, _worker.js).",
    "",
    lib.trimEnd(),
    "",
    index.trimEnd(),
    "",
  ].join("\n");

  await rm(OUT_DIR, { recursive: true, force: true });
  await mkdir(OUT_DIR, { recursive: true });
  await writeFile(path.join(OUT_DIR, "_worker.js"), bundle, "utf8");
  await writeFile(
    path.join(OUT_DIR, "_routes.json"),
    `${JSON.stringify({ version: 1, include: ["/*"], exclude: [] }, null, 2)}\n`,
    "utf8",
  );

  const moduleUrl = `${pathToFileURL(path.join(OUT_DIR, "_worker.js")).href}?t=${Date.now()}`;
  const built = await import(moduleUrl);
  if (typeof built.default?.fetch !== "function") {
    throw new Error("generated _worker.js does not export default.fetch");
  }
  const health = await built.default.fetch(new Request("https://pages.local/health"));
  if (health.status !== 200) {
    throw new Error(`generated _worker.js health check returned HTTP ${health.status}`);
  }
  process.stdout.write(`Built Cloudflare Pages bundle: ${path.relative(ROOT, OUT_DIR)}\n`);
}

main().catch((error) => {
  process.stderr.write(`Pages bundle build failed: ${error.message}\n`);
  process.exitCode = 1;
});
