# ADeona feedback backend（Cloudflare Pages Functions）

`POST /v1/feedback` 接收 App 经用户确认上传的**漏拦、误拦、准确拦截**三类已显式标记的 JSONL 文档；服务端再次校验并白名单化字段，用 AES-256-GCM 加密为信封，写入 Cloudflare **KV**（`FEEDBACK_KV`，key 前缀 `inbox:`，90 天 TTL）。模型侧用独立 Bearer token 导出并确认删除。

本目录以 **Cloudflare Pages 高级模式（`_worker.js`）** 为部署目标；不需要 GitHub PAT，仓库里不存反馈信封，也不把用户明文写入 Worker 日志或 KV。GitHub Contents API 提交方案已退役。

## 文件

- `src/index.js`：`fetch` 入口与路由：`GET /health`、`POST /v1/feedback`、`GET /v1/export`、`POST /v1/ack`，以及更新清单代理 `GET /update/{config,model,client}.json`。
- `src/lib.js`：纯函数与 KV 辅助：校验、uploader 规范化、AES-GCM、导出/确认、Bearer 鉴权和常量时间比较。
- `build-pages.mjs`：把 `src/lib.js` + `src/index.js` 打成自包含的 `dist/_worker.js` 与 `dist/_routes.json`；构建后本地 import 生成的模块并请求 `/health` 自检。
- `test/*.mjs`：Node 内置 test runner 单测；不依赖 Wrangler 和真实 Cloudflare 凭据。
- `wrangler.toml`：**Pages** 配置：`pages_build_output_dir = "dist"`、`compatibility_date`、`[[kv_namespaces]] binding = "FEEDBACK_KV"`（当前 id `8e87289d4e6f4742a01198cbb7f39f4d`）。Pages 不识别 Workers-only 的 `main`，因此这里故意没有 `main`。
- `wrangler.worker.toml`：可选的普通 Worker 部署配置（`main = "src/index.js"`，单独部署名 `adeona-feedback-worker`）；主目标 Pages 不使用。
- `.dev.vars.example`：本地开发变量样例。
- `docs/DEPLOYMENT.md`：完整 Pages 部署、secrets、验证、App 配置与故障排查。

## 本地测试与构建

要求 Node.js 20+（当前使用 Node 24）：

```powershell
node --test server/feedback-worker/test/*.mjs
# 或在 server/feedback-worker 下：
npm test
```

测试覆盖：三类已标记行（`missed_ad/1`、`feedback/0`、`feedback/1`）及混合文档、非法 source/label 与非法混合文档拒绝、uploader 规范化、AES-GCM 解密与篡改拒绝、信封字段、KV 存取、export 鉴权、ack 幂等、HTTP 路由、以及 build 产物可直接加载。测试用内存假 KV，不访问网络。

```powershell
cd server/feedback-worker
npm run build:pages      # 生成 dist/_worker.js、dist/_routes.json（dist/ 被忽略）
```

## 上传契约（App → Pages）

请求（`Content-Type: application/json`）：

```json
{
  "schema": "adeona-feedback-v1",
  "consent": true,
  "uploader": "昵称或匿名",
  "clientVersion": "1.2.0",
  "modelVersion": "5.0.0",
  "document": "{\"text\":\"...\",\"label\":1,\"source\":\"missed_ad\"}\n{\"text\":\"...\",\"label\":0,\"source\":\"feedback\"}\n{\"text\":\"...\",\"label\":1,\"source\":\"feedback\"}\n"
}
```

- 请求体与 `document` 均 ≤ 2 MiB（UTF-8 字节）；`document` 1–2000 条非空 JSONL；中间空行或坏 JSON 整包拒绝。
- 每行必须是以下三类之一，且 `label` 必须是整数（拒绝布尔、字符串、小数）：
  - 漏拦：`source: "missed_ad"`, `label: 1`；
  - 误拦：`source: "feedback"`, `label: 0`；
  - 准确拦截：`source: "feedback"`, `label: 1`。
- 未知 `source`、错误标签组合、空/超长 `text`（trim 后非空且 ≤ 4000 Unicode 码点）以及任意非法混合行整包拒绝。按 App 约定，只有用户显式标记的这三类样本才会进入 `document`。
- 行内仅保留 `text`、`label`、`source`、`app`、`package`、`score`、`timestamp`、`model_version`、`notification_id`；未知字段丢弃。
- `uploader`：trim、去控制字符/双向控制符，空白/空 => `"匿名"`，≤ 32 码点且按 Unicode 码点截断。
- `clientVersion` / `modelVersion`：trim、去控制字符，≤ 64 码点；缺省为空串。
- `consent` 必须严格 `true`，`schema` 必须严格 `adeona-feedback-v1`；否则 400/413，绝不部分接收。

成功（200）：

```json
{"ok":true,"id":"20261222-110000-ab12cd","accepted":3}
```

错误（非 2xx，不包含用户文本、token 或密钥）：

```json
{"ok":false,"error":"invalid_label"}
```

状态码：400 校验失败、401 未授权、404 未知路径、405 方法不允许、413 过大、500 `server_misconfigured` / `storage_error` / `internal_error`。

## 加密信封

- AES-256-GCM；密钥 `FEEDBACK_AES_KEY` 为标准 base64，解码后必须恰好 32 字节（配置错误返回 500 `server_misconfigured`，不打印值）。
- 每次上传 12 字节随机 IV；AAD 为 ASCII `adeona-feedback-v1`；`data` = 标准 base64（带 padding）的 `ciphertext || 16 字节 tag`。
- KV value（也是导出给模型的对象）：

```json
{"v":1,"id":"20261222-110000-ab12cd","alg":"A256GCM","iv":"...","data":"..."}
```

- 解密后的明文对象（仅存于密文中，模型侧临时解密）：

```json
{
  "schema": "adeona-feedback-v1",
  "uploader": "昵称或匿名",
  "clientVersion": "1.2.0",
  "modelVersion": "5.0.0",
  "receivedAt": "2026-12-22T11:00:00.000Z",
  "lines": [
    {"text": "...", "label": 1, "source": "missed_ad", "app": "...", "package": "...",
     "score": 0.42, "timestamp": 1790000000000, "model_version": "5.0.0", "notification_id": 7},
    {"text": "...", "label": 0, "source": "feedback", "app": "...", "package": "...",
     "score": 0.42, "timestamp": 1790000000000, "model_version": "5.0.0", "notification_id": 8},
    {"text": "...", "label": 1, "source": "feedback", "app": "...", "package": "...",
     "score": 0.42, "timestamp": 1790000000000, "model_version": "5.0.0", "notification_id": 9}
  ]
}
```

- ID：`<yyyyMMdd-HHmmss UTC>-<6 位小写 hex>`。
- KV key：`inbox:<id>`；TTL 90 天（`expirationTtl: 7776000`）。
- 同一把 AES key 必须与模型消费端一致；v1 无 key id，旧信封只在该 key 下可解，不要随意轮换。

## 模型导出 / 确认（模型消费端 → Pages）

需要 `Authorization: Bearer <FEEDBACK_EXPORT_TOKEN>`；token 仅配置在 Pages 与模型 workflow secrets，不进入 App 或仓库。

- `GET /v1/export?limit=100`：列出 `inbox:` 前缀并返回加密信封，不删除。`limit` 默认 100、最大 500。坏 key、坏 JSON 或非对象 value 会被跳过；不返回明文。响应 `{"items":[{"key":"inbox:<id>","envelope":{...}}]}`。
- `POST /v1/ack`：`{"keys":["inbox:<id>", ...]}`，校验 key 格式、去重，逐个删除；缺失 key 视为已删（幂等）。用于模型侧确认已成功处理。
- 鉴权失败返回 401；token 比较为常量时间。KV 列表是最终一致，模型侧需按已处理记录幂等去重。
- 也可用 `wrangler kv key get --namespace-id <KV_ID> --remote "inbox:<id>"` 人工核验，但请避免把密文/明文打进公开日志。

## 更新清单代理（App → Pages）

- `GET /update/config.json`、`/update/model.json`、`/update/client.json`：只允许这三个文件；从 GitHub `raw.githubusercontent.com/kaixuanjun/ADeona/main/update/<file>` 取最新内容（带时间戳绕过缓存），失败时回退 jsDelivr；返回 `Content-Type: application/json`、`Cache-Control: no-store`。
- 其他 `/update/*` 返回 404，非 GET 返回 405；不读取/不暴露 KV 与 secrets。
- 目的：jsDelivr 的 `@main` 分支缓存不可靠，发布后仍可能返回旧清单；App v1.3.1 起默认 `UPDATE_BASE_URL = https://adeona-feedback.pages.dev/update/`。

## 运行变量 / secrets

| 名称 | 位置 | 说明 |
| --- | --- | --- |
| `FEEDBACK_AES_KEY` | Pages secret / 模型侧 secret | 必填；32 字节随机密钥的标准 base64（32 B 解码） |
| `FEEDBACK_EXPORT_TOKEN` | Pages secret / 模型侧 secret | 必填；≥32 字符随机 Bearer；建议 `openssl rand -hex 32` |
| `FEEDBACK_KV` | `wrangler.toml` binding | 必填 KV namespace，key 前缀 `inbox:`；id 见 `wrangler.toml` |

不再需要 `GITHUB_TOKEN`、`FEEDBACK_REPO`、`FEEDBACK_BRANCH`。

## 部署

```powershell
cd server/feedback-worker
npm run build:pages
npx wrangler@4 pages project create adeona-feedback --production-branch main   # 已存在则跳过
npx wrangler@4 pages secret put FEEDBACK_AES_KEY --project-name adeona-feedback
npx wrangler@4 pages secret put FEEDBACK_EXPORT_TOKEN --project-name adeona-feedback
npx wrangler@4 pages deploy dist --project-name adeona-feedback --branch main
```

首次部署日志会给出真实 Pages URL；健康检查 `GET <WORKER_URL>/health`，然后按 `docs/DEPLOYMENT.md` 上传合成样例并把实际 `https://.../v1/feedback` 写入 `update/config.json`。`.github/workflows/deploy-feedback-worker.yml` 可用仓库 secrets `CLOUDFLARE_API_TOKEN`、`CLOUDFLARE_ACCOUNT_ID`、`FEEDBACK_AES_KEY`、`FEEDBACK_EXPORT_TOKEN` 自动执行同一流程。

不要用 `wrangler deploy` 部署本目录的 Pages 配置（`wrangler.toml` 无 `main`）；普通 Worker 目标仅在需要时使用 `wrangler.worker.toml`。
