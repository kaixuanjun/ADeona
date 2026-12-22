# ADeona feedback Worker

`POST /v1/feedback` 接收 App 已由用户确认上传的「漏拦」JSONL 文档，服务端再次校验后，用
AES-256-GCM 加密为信封并提交到 GitHub 仓库的 `feedback/inbox/<yyyy>/<id>.json`。Worker
不记录请求正文或用户文本，且只把白名单字段放入密文。

## 文件

- `src/index.js`：Cloudflare Worker 入口与路由（`GET /health`、`POST /v1/feedback`）。
- `src/lib.js`：可单测的校验、加密、ID/路径、GitHub Contents API 提交与冲突重试逻辑。
- `test/*.mjs`：Node 内置 test runner 单测；不依赖 wrangler。
- `wrangler.toml`：Worker 配置；secrets 不写在里面。
- `.dev.vars.example`：本地 `wrangler dev` 配置样例。

## 本地测试

要求 Node.js 20+（本机使用 Node 24）：

```powershell
node --test server/feedback-worker/test/*.mjs
```

测试覆盖：仅 `source=missed_ad && label=1`、非法/混合文档拒绝、uploader 规范化、加密解密
往返、信封字段、AES-GCM AAD/截断认证标签、GitHub 路径与 PUT 请求、冲突重试、HTTP 路由和
错误响应。

## 请求 / 响应契约

请求：

```json
{
  "schema": "adeona-feedback-v1",
  "consent": true,
  "uploader": "昵称或匿名",
  "clientVersion": "1.2.0",
  "modelVersion": "5.0.0",
  "document": "{\"text\":\"...\",\"label\":1,\"source\":\"missed_ad\",...}\n"
}
```

- 请求体 ≤ 2 MiB（UTF-8 字节）；`document` ≤ 2 MiB、≤ 2000 条非空 JSONL 行；至少 1 行。
- 每行只允许 `source: "missed_ad"` 且 `label: 1`；`text` 非空且 ≤ 4000 个 Unicode 码点。
- JSONL 末尾的空行会被忽略；中间空行、坏 JSON、混合来源、`label != 1` 等会导致整包 400，
  不会部分接收。
- 行内只保留：`text`、`label`、`source`、`app`、`package`、`score`、`timestamp`、
  `model_version`、`notification_id`。未知字段一律丢弃，不透传。
- `uploader`：trim、去控制字符/双向控制符，空或只剩空白 => `"匿名"`，≤ 32 个 Unicode 码点。
- `clientVersion` / `modelVersion`：trim、去控制字符，≤ 64 码点；缺省为空字符串。

成功（200）：

```json
{"ok":true,"id":"20261222-110000-ab12cd","accepted":2}
```

错误（非 2xx，绝不包含用户文本）：

```json
{"ok":false,"error":"invalid_label"}
```

常见状态码：400 校验失败、413 请求/文档过大、404 未知路径、405 方法不允许、500 服务端
配置缺失、502 GitHub 提交失败或冲突重试耗尽。

## 加密与仓库格式

- 算法：AES-256-GCM；密钥 `FEEDBACK_AES_KEY` 为标准 base64，解码后必须恰好 32 字节。
- IV：每次提交 12 随机字节，标准 base64（带 padding）。
- AAD：ASCII 字符串 `adeona-feedback-v1`。
- `data`：标准 base64（带 padding）的 `ciphertext || 16-byte GCM tag`（WebCrypto 输出格式）。
- 信封（文件内容直接是此 JSON，UTF-8）：

```json
{"v":1,"id":"20261222-110000-ab12cd","alg":"A256GCM","iv":"...","data":"..."}
```

- 明文对象：

```json
{
  "schema": "adeona-feedback-v1",
  "uploader": "昵称或匿名",
  "clientVersion": "1.2.0",
  "modelVersion": "5.0.0",
  "receivedAt": "2026-12-22T11:00:00.000Z",
  "lines": [
    {"text": "...", "label": 1, "source": "missed_ad", "app": "...", "package": "...",
     "score": 0.42, "timestamp": 1790000000000, "model_version": "5.0.0", "notification_id": 7}
  ]
}
```

- ID：`yyyyMMdd-HHmmss-<6 位小写 hex>`（UTC）；路径：
  `feedback/inbox/<yyyy>/<id>.json`。
- GitHub Contents API：`PUT /repos/{owner}/{repo}/contents/{path}`，body 含
  `message: "feedback: <id>"`、`content`（文件字节的 base64）与 `branch`；新建文件时不带
  `sha`。冲突（HTTP 409/422）时使用新的随机 id 重试，最多 3 次重试（共 4 次尝试），绝不
  覆盖已存在的 inbox 文件。

## 环境变量 / secrets

| 名称 | 类型 | 说明 |
| --- | --- | --- |
| `GITHUB_TOKEN` | secret，必填 | Fine-grained PAT，目标仓库 `Contents: Read and write` |
| `FEEDBACK_AES_KEY` | secret，必填 | 32 字节随机密钥的标准 base64 |
| `FEEDBACK_REPO` | 可选 | 默认 `kaixuanjun/ADeona` |
| `FEEDBACK_BRANCH` | 可选 | 默认 `main` |

部署与端到端配置见 [docs/DEPLOYMENT.md](../../docs/DEPLOYMENT.md)。
