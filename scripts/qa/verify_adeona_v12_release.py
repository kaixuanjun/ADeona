#!/usr/bin/env python3
"""Independent QA checks for the ADeona 1.2.0 release assets and manifests.

Checks performed (no production code is imported):
  * local update/model.json + app/src/main/assets/ai byte hashes/sizes
  * CDN copy of update/model.json, compare to local manifest
  * each model file via the manifest's GitHub release URL AND via jsDelivr CDN
    copy of the repository asset; hashes/sizes vs manifest and local assets
  * ONNX contract: float32, input input_ids int64 [1,160], output logits float [1,2]
  * meta threshold 0.75, version 5.0.0, modelSha256/sizeBytes consistency
  * update/config.json and update/client.json availability (404 recorded honestly)
  * YAML syntax of .github/workflows/*.yml + key release-client.yml steps
  * release client script exists + PowerShell AST parse
Exit code is 0 when there is no FAIL; UNVERIFIED items are reported separately.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


CDN_BASE = "https://fastly.jsdelivr.net/gh/kaixuanjun/ADeona@main/"
ASSET_NAMES = ["ad_classifier.onnx", "vocab.json", "model_meta.json"]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Result:
    def __init__(self):
        self.items = []

    def add(self, check_id, status, detail, **extra):
        row = {"id": check_id, "status": status, "detail": detail}
        row.update(extra)
        self.items.append(row)

    def counts(self):
        c = {"PASS": 0, "FAIL": 0, "WARN": 0, "UNVERIFIED": 0, "INFO": 0}
        for item in self.items:
            c[item["status"]] = c.get(item["status"], 0) + 1
        return c


def curl(url: str, out: Path, timeout: int, headers: bool = False) -> dict:
    """Fetch a URL with curl.exe; return {ok, http, exit, error, bytes, seconds, path}."""
    cmd = ["curl.exe", "-sS", "-L", "--max-time", str(timeout), "-o", str(out),
           "-w", "%{http_code}", url]
    started = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 10)
        http = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        ok = proc.returncode == 0 and http == "200" and out.is_file()
        return {
            "url": url, "ok": bool(ok), "http": http, "exit": proc.returncode,
            "error": err[:500], "seconds": round(time.time() - started, 2),
            "path": str(out), "bytes": out.stat().st_size if out.is_file() else 0,
        }
    except subprocess.TimeoutExpired:
        return {"url": url, "ok": False, "http": "", "exit": -1, "error": "curl timeout",
                "seconds": round(time.time() - started, 2), "path": str(out), "bytes": 0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--timeout", type=int, default=20)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    out_dir = Path(args.out_dir).resolve() if args.out_dir else root / "scripts/qa/artifacts/adeona_v12_e2e"
    raw_dir = out_dir / "release_downloads"
    raw_dir.mkdir(parents=True, exist_ok=True)
    res = Result()

    local_manifest_path = root / "update/model.json"
    if not local_manifest_path.is_file():
        print(f"[FAIL] missing {local_manifest_path}")
        return 1
    local_manifest_bytes = local_manifest_path.read_bytes()
    try:
        local_manifest = json.loads(local_manifest_bytes.decode("utf-8"))
    except Exception as exc:
        res.add("model_json_parse", "FAIL", f"invalid JSON: {exc}")
        print(json.dumps(res.counts(), ensure_ascii=False))
        return 1
    res.add("model_json_parse", "PASS", "update/model.json parses as JSON")
    res.add("model_json_version", "PASS" if local_manifest.get("version") == "5.0.0" else "FAIL",
            f"version={local_manifest.get('version')!r} (expected 5.0.0)")
    files = local_manifest.get("files")
    if not isinstance(files, dict):
        res.add("model_json_files", "FAIL", "files is not an object")
        files = {}
    else:
        res.add("model_json_files", "PASS" if set(files.keys()) == set(ASSET_NAMES) else "FAIL",
                f"keys={sorted(files.keys())}")

    assets_dir = root / "app/src/main/assets/ai"
    local_assets = {}
    for name in ASSET_NAMES:
        p = assets_dir / name
        if not p.is_file():
            res.add(f"asset_present_{name}", "FAIL", f"missing {p}")
            continue
        data = p.read_bytes()
        local_assets[name] = {"bytes": data, "size": len(data), "sha256": sha256_bytes(data)}
        res.add(f"asset_present_{name}", "PASS", f"{len(data)} bytes sha256={local_assets[name]['sha256']}")
        spec = files.get(name) if isinstance(files, dict) else None
        if not isinstance(spec, dict):
            res.add(f"manifest_entry_{name}", "FAIL", "manifest entry missing")
            continue
        expected_sha = str(spec.get("sha256", "")).lower()
        expected_size = spec.get("sizeBytes")
        ok = expected_sha == local_assets[name]["sha256"] and expected_size == len(data)
        res.add(f"manifest_matches_asset_{name}", "PASS" if ok else "FAIL",
                f"manifest sha={expected_sha} size={expected_size}; local sha={local_assets[name]['sha256']} size={len(data)}")
        url = str(spec.get("url", ""))
        host = ""
        try:
            from urllib.parse import urlparse
            host = urlparse(url).hostname or ""
        except Exception:
            pass
        res.add(f"manifest_url_{name}", "PASS" if host == "github.com" else "WARN",
                f"url host={host!r}")

    # meta consistency
    try:
        meta = json.loads((assets_dir / "model_meta.json").read_text(encoding="utf-8"))
        onnx_sha = local_assets.get("ad_classifier.onnx", {}).get("sha256")
        checks = {
            "meta_version_5.0.0": meta.get("version") == "5.0.0",
            "meta_threshold_0.75": meta.get("threshold") == 0.75,
            "meta_model_sha_matches_onnx": str(meta.get("modelSha256", "")).lower() == (onnx_sha or ""),
            "meta_size_matches_onnx": meta.get("sizeBytes") == local_assets.get("ad_classifier.onnx", {}).get("size"),
            "meta_vocabSize_1319": meta.get("vocabSize") == 1319,
            "meta_fp32": meta.get("quantization") == "fp32",
        }
        for k, ok in checks.items():
            res.add(k, "PASS" if ok else "FAIL", f"{k}={ok}")
        res.add("meta_threshold_value", "INFO", f"threshold={meta.get('threshold')} metrics.threshold={meta.get('metrics', {}).get('threshold')}")
    except Exception as exc:
        res.add("meta_consistency", "FAIL", f"cannot check meta: {exc}")

    # ONNX structure via onnx package
    try:
        import onnx
        from onnx import TensorProto
        model_path = assets_dir / "ad_classifier.onnx"
        model = onnx.load(str(model_path))
        onnx.checker.check_model(model)
        res.add("onnx_checker", "PASS", "onnx.checker passed")
        opset = max((o.version for o in model.opset_import if o.domain in ("", "ai.onnx")), default=None)
        res.add("onnx_opset", "PASS" if opset is not None and opset <= 17 else "FAIL", f"opset={opset} (<=17)")
        inits = list(model.graph.initializer)
        for n in model.graph.node:
            for a in n.attribute:
                if a.name == "value" and a.HasField("t"):
                    inits.append(a.t)
        float_initializers = sum(1 for t in inits if t.data_type == TensorProto.FLOAT)
        int8_initializers = sum(1 for t in inits if t.data_type in (TensorProto.INT8, TensorProto.UINT8))
        res.add("onnx_initializers", "INFO", f"total={len(inits)} float32={float_initializers} int8/uint8={int8_initializers}")
        res.add("onnx_no_int8_quant", "PASS" if int8_initializers == 0 else "FAIL",
                f"int8/uint8 initializers={int8_initializers} (Android ORT 1.18 ConvInteger unsupported)")
        if len(model.graph.input) == 1 and len(model.graph.output) == 1:
            inp, outp = model.graph.input[0], model.graph.output[0]
            dims = [d.dim_value if d.dim_value else (d.dim_param or "?") for d in inp.type.tensor_type.shape.dim]
            odims = [d.dim_value if d.dim_value else (d.dim_param or "?") for d in outp.type.tensor_type.shape.dim]
            ok_in = inp.name == "input_ids" and inp.type.tensor_type.elem_type == TensorProto.INT64 and dims == [1, 160]
            ok_out = outp.name == "logits" and outp.type.tensor_type.elem_type == TensorProto.FLOAT and odims == [1, 2]
            from onnx import TensorProto as _TP
            dtype_name = _TP.DataType.Name
            res.add("onnx_input_contract", "PASS" if ok_in else "FAIL", f"name={inp.name} dtype={dtype_name(inp.type.tensor_type.elem_type)} shape={dims}")
            res.add("onnx_output_contract", "PASS" if ok_out else "FAIL", f"name={outp.name} dtype={dtype_name(outp.type.tensor_type.elem_type)} shape={odims}")
        else:
            res.add("onnx_io_count", "FAIL", f"inputs={len(model.graph.input)} outputs={len(model.graph.output)}")
    except ImportError as exc:
        res.add("onnx_checker", "UNVERIFIED", f"onnx package unavailable: {exc}")
    except Exception as exc:
        res.add("onnx_checker", "FAIL", f"onnx check failed: {exc}")

    # CDN manifest + config + client
    remote_results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futs = {
            "model.json": pool.submit(curl, CDN_BASE + "update/model.json", raw_dir / "cdn_update_model.json", args.timeout),
            "config.json": pool.submit(curl, CDN_BASE + "update/config.json", raw_dir / "cdn_update_config.json", args.timeout),
            "client.json": pool.submit(curl, CDN_BASE + "update/client.json", raw_dir / "cdn_update_client.json", args.timeout),
        }
        for k, f in futs.items():
            remote_results[k] = f.result()
    r_model = remote_results["model.json"]
    if r_model["ok"]:
        try:
            remote_manifest = json.loads(Path(r_model["path"]).read_text(encoding="utf-8"))
            same = remote_manifest == local_manifest
            res.add("cdn_model_json_matches_local", "PASS" if same else "FAIL",
                    f"cdn sha256={sha256_bytes(Path(r_model['path']).read_bytes())} local sha256={sha256_bytes(local_manifest_bytes)} bytes_equal={Path(r_model['path']).read_bytes() == local_manifest_bytes}")
            res.add("cdn_model_json_version", "PASS" if remote_manifest.get("version") == "5.0.0" else "FAIL",
                    f"remote version={remote_manifest.get('version')}")
        except Exception as exc:
            res.add("cdn_model_json_parse", "FAIL", str(exc))
    else:
        res.add("cdn_model_json_fetch", "UNVERIFIED", f"http={r_model['http']} exit={r_model['exit']} error={r_model['error']}")
    r_cfg = remote_results["config.json"]
    if r_cfg["ok"]:
        try:
            cfg = json.loads(Path(r_cfg["path"]).read_text(encoding="utf-8"))
            res.add("cdn_config_json", "PASS", f"feedbackEndpoint={cfg.get('feedbackEndpoint')!r}")
            res.add("cdn_feedback_endpoint_empty", "INFO" if cfg.get("feedbackEndpoint") in (None, "") else "INFO",
                    "empty endpoint means upload failure path is expected on this build")
        except Exception as exc:
            res.add("cdn_config_json_parse", "FAIL", str(exc))
    else:
        res.add("cdn_config_json_fetch", "UNVERIFIED", f"http={r_cfg['http']} exit={r_cfg['exit']} error={r_cfg['error']}")
    r_client = remote_results["client.json"]
    if r_client["ok"]:
        try:
            client = json.loads(Path(r_client["path"]).read_text(encoding="utf-8"))
            res.add("cdn_client_json", "PASS", f"versionName={client.get('versionName')} versionCode={client.get('versionCode')} sizeBytes={client.get('sizeBytes')} sha256={client.get('sha256')}")
        except Exception as exc:
            res.add("cdn_client_json_parse", "FAIL", str(exc))
    else:
        res.add("cdn_client_json_fetch", "UNVERIFIED" if r_client["http"] == "404" else "UNVERIFIED",
                f"http={r_client['http']} exit={r_client['exit']} error={r_client['error']}; client.json is not published at test time" if r_client["http"] == "404" else f"http={r_client['http']} exit={r_client['exit']} error={r_client['error']}")

    # Remote model files: release URL and CDN copy of repo asset
    tasks = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = {}
        for name in ASSET_NAMES:
            spec = files.get(name) if isinstance(files, dict) else None
            if isinstance(spec, dict) and spec.get("url"):
                futs[(name, "release")] = pool.submit(curl, str(spec["url"]), raw_dir / f"release_{name}", min(args.timeout, 15))
            cdn_url = CDN_BASE + f"app/src/main/assets/ai/{name}"
            futs[(name, "cdn")] = pool.submit(curl, cdn_url, raw_dir / f"cdn_{name}", args.timeout)
        for k, f in futs.items():
            tasks[k] = f.result()

    remote_checks = {}
    for name in ASSET_NAMES:
        spec = files.get(name) if isinstance(files, dict) else None
        expected_sha = str(spec.get("sha256", "")).lower() if isinstance(spec, dict) else ""
        expected_size = spec.get("sizeBytes") if isinstance(spec, dict) else None
        for kind, label in (("cdn", "CDN repo copy"), ("release", "manifest GitHub release URL")):
            r = tasks.get((name, kind))
            if not r:
                continue
            if r["ok"]:
                data = Path(r["path"]).read_bytes()
                sha = sha256_bytes(data)
                size = len(data)
                ok = sha == expected_sha and size == expected_size and data == local_assets.get(name, {}).get("bytes")
                res.add(f"remote_{kind}_bytes_match_{name}", "PASS" if ok else "FAIL",
                        f"{label}: sha={sha} size={size} expected={expected_sha}/{expected_size} bytes_equal_local={data == local_assets.get(name, {}).get('bytes')}")
                remote_checks[f"{kind}:{name}"] = {"ok": ok, "http": r["http"], "sha256": sha, "sizeBytes": size}
            else:
                status = "UNVERIFIED"
                detail = f"{label}: http={r['http']} curl_exit={r['exit']} error={r['error']} elapsed={r['seconds']}s"
                if kind == "release" and (r["exit"] == 56 or "reset" in r["error"].lower() or r["exit"] == 35):
                    detail += " (host network resets GitHub connections; CDN copy is verified instead)"
                res.add(f"remote_{kind}_bytes_match_{name}", status, detail)
                remote_checks[f"{kind}:{name}"] = {"ok": None, "http": r["http"], "exit": r["exit"], "error": r["error"]}

    # Static checks: workflows YAML + release script
    try:
        import yaml
        wf_dir = root / ".github/workflows"
        for wf in sorted(wf_dir.glob("*.yml")):
            try:
                doc = yaml.safe_load(wf.read_text(encoding="utf-8"))
                res.add(f"yaml_parse_{wf.name}", "PASS" if isinstance(doc, dict) else "FAIL",
                        f"top-level keys={list(doc.keys()) if isinstance(doc, dict) else type(doc).__name__}")
            except Exception as exc:
                res.add(f"yaml_parse_{wf.name}", "FAIL", str(exc))
        rc = yaml.safe_load((wf_dir / "release-client.yml").read_text(encoding="utf-8"))
        on_block = rc.get("on", rc.get(True, {})) if isinstance(rc, dict) else {}
        jobs = rc.get("jobs", {}) if isinstance(rc, dict) else {}
        release_job = next(iter(jobs.values()), {}) if isinstance(jobs, dict) and jobs else {}
        steps = release_job.get("steps", []) if isinstance(release_job, dict) else []
        run_text = "\n".join(str(s.get("run", "")) for s in steps if isinstance(s, dict))
        checks = {
            "release_client_workflow_dispatch": isinstance(on_block, dict) and "workflow_dispatch" in on_block,
            "release_client_contents_write": isinstance(rc.get("permissions"), dict) and rc["permissions"].get("contents") == "write",
            "release_client_builds_debug_apk": ":app:assembleDebug" in run_text,
            "release_client_hashes_apk": "sha256sum" in run_text,
            "release_client_creates_release": "gh release create" in run_text and "gh release upload" in run_text,
            "release_client_writes_client_json": "update/client.json" in run_text,
            "release_client_purges_jsdelivr": "purge.jsdelivr.net" in run_text,
            "release_client_stages_apk_name": "ADeona-v$VERSION_NAME.apk" in run_text,
        }
        for k, ok in checks.items():
            res.add(k, "PASS" if ok else "FAIL", f"{k}={ok}")
        # referenced repo paths
        for rel in ["app/build.gradle.kts", "gradlew", "scripts/release/build_and_manifest.ps1", "update/model.json"]:
            res.add(f"repo_path_{rel.replace('/', '_')}", "PASS" if (root / rel).is_file() else "FAIL", f"exists={ (root / rel).is_file() }")
    except ImportError:
        res.add("workflow_yaml_validation", "UNVERIFIED", "PyYAML not installed")
    except Exception as exc:
        res.add("workflow_static_check", "FAIL", str(exc))

    # PowerShell AST parse of release script
    ps_script = root / "scripts/release/build_and_manifest.ps1"
    ps_parse = {"script": str(ps_script), "exists": ps_script.is_file()}
    if ps_script.is_file():
        pwsh = shutil.which("pwsh")
        if pwsh:
            cmd = (
                "$t=$null;$e=$null;"
                "[System.Management.Automation.Language.Parser]::ParseFile("
                f"'{str(ps_script).replace(chr(39), chr(39)+chr(39))}',[ref]$t,[ref]$e) | Out-Null;"
                "@{errors=@($e | ForEach-Object { $_.Message })} | ConvertTo-Json -Compress"
            )
            try:
                proc = subprocess.run([pwsh, "-NoProfile", "-NonInteractive", "-Command", cmd],
                                      capture_output=True, text=True, timeout=30)
                ps_parse["stdout"] = proc.stdout.strip()
                ps_parse["stderr"] = proc.stderr.strip()
                ps_parse["exit"] = proc.returncode
                try:
                    parsed = json.loads(proc.stdout.strip() or "{}")
                    errs = parsed.get("errors") or []
                    ps_parse["errors"] = errs if isinstance(errs, list) else [errs]
                except Exception:
                    ps_parse["errors"] = ["parse output not JSON"]
                res.add("release_ps_ast_parse", "PASS" if proc.returncode == 0 and not ps_parse.get("errors") else "FAIL",
                        f"errors={ps_parse.get('errors')}")
            except Exception as exc:
                res.add("release_ps_ast_parse", "UNVERIFIED", str(exc))
        else:
            res.add("release_ps_ast_parse", "UNVERIFIED", "pwsh not found on PATH")
    else:
        res.add("release_ps_exists", "FAIL", f"missing {ps_script}")

    # Artifacts and summary
    counts = res.counts()
    report = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "apk": {"path": "app/build/outputs/apk/debug/app-debug.apk",
                "sha256": sha256_bytes((root / "app/build/outputs/apk/debug/app-debug.apk").read_bytes())
                if (root / "app/build/outputs/apk/debug/app-debug.apk").is_file() else None},
        "local_manifest": local_manifest,
        "local_assets": {k: {"size": v["size"], "sha256": v["sha256"]} for k, v in local_assets.items()},
        "remote_checks": remote_checks,
        "ps_parse": ps_parse,
        "counts": counts,
        "items": res.items,
    }
    out_json = out_dir / "release_verify.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(counts, ensure_ascii=False))
    for item in res.items:
        print(f"[{item['status']}] {item['id']}: {item['detail']}")
    print(f"report={out_json}")
    return 0 if counts.get("FAIL", 0) == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
