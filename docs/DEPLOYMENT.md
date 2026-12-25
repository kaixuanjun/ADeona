# ADeona 发布与反馈后端部署指南

本文覆盖两条链路：

1. **反馈后端**：Android App → Cloudflare **Pages**（`_worker.js` 高级模式，校验 + AES-256-GCM）→ **Cloudflare KV**（`inbox:<id>` 加密信封，TTL 90 天）→ 模型侧用 Bearer token 拉取并确认删除。
2. **客户端发布**：GitHub Actions 用固定 release keystore 构建 Release 签名 APK（本地脚本可构建 Debug 或接收已有 APK）→ GitHub Release（`client-v<version>`）→ 更新 `update/client.json`，App 由 Pages `/update/` 无缓存清单代理读取（v1.3.1 起）。

当前状态：GitHub 公共仓库 `kaixuanjun/ADeona` 已上线；Cloudflare KV namespace 已创建并绑定为 `FEEDBACK_KV`（id `8e87289d4e6f4742a01198cbb7f39f4d`）；Pages 已部署到 `https://adeona-feedback.pages.dev`，后端已升级为三类训练记录校验（漏拦/误拦/准确，`POST /v1/feedback` → AES-256-GCM → KV，Bearer `/v1/export` 拉取，`POST /v1/ack` 确认），维护者与 QA 已实测上传、导出、解密与 ack。`update/config.json` 为 `https://adeona-feedback.pages.dev/v1/feedback`（由 lead 维护，不要覆盖）。GitHub Actions 所需的 `FEEDBACK_EXPORT_URL`、`FEEDBACK_EXPORT_TOKEN`、`FEEDBACK_AES_KEY` 已写入仓库 secrets；固定 release keystore 的四个签名 secret 也已配置。**客户端发布已跑通**：`release-client.yml` 已发布 `client-v1.2.0`（SHA-256 `46cf57f5…5e7a0bb62`）与 `client-v1.2.1`（`ADeona-v1.2.1.apk`，SHA-256 `81ec450dfc81ebe2de5ff29439dd03db463f511a19f0aaa9a6239dc62c10064e`）并自动提交 `update/client.json`。手动重训 run `50974786184` 验证了 KV 拉取链路（3 个加密信封、2 条有效 <20，跳过重训且未 ack）。**模型 v5.1.0（Pareto 候选 E）**：自动门禁 locked600 未通过，自动发布仍会拒绝；lead 于 2026-12-22 在 ADeona v1.3.0 中手动发布，三资产在 GitHub Release `model-v5.1.0`、`update/model.json` 已指向该版本，门禁与阈值未改动（权衡见 `docs/MODEL_CARD.md` §10）。ADeona v1.3.0 的功能验收见 `docs/QA_REPORT.md` §20。**当前分发版本 ADeona v1.3.1（versionCode 7）**：Pages 额外部署无缓存清单代理 `GET /update/{config,model,client}.json`（白名单转发 GitHub `main` 的 `update/` 文件，`Cache-Control: no-store`，已线上验证 config、model 5.1.0、client 1.3.1）；`release-client.yml` run `51078711657` 已发布 `client-v1.3.1 / ADeona-v1.3.1.apk`（SHA-256 `eb7679e2fb3541ca15e12dc9a9d46400c0dd4ae615ff79004786a15da32fd804`）并提交 `update/client.json`（versionCode 7 / 1.3.1 / 提交 `c423874`）；v1.3.1 不改变模型与业务逻辑，仅修复旧 jsDelivr `@main` 缓存导致更新源长期滞后的分发问题，最终验收见 §21。**模型 v5.2.0（Pareto 候选 A）**：针对「刘金宗—九想：卧槽牛逼」误拦，自动门禁 locked600 仍未通过（R .7704 / AUC .9727），lead 于 2026-12-23 在 ADeona v1.4.0 手动发布，三资产在 GitHub Release `model-v5.2.0`、`update/model.json` 已指向该版本（权衡见 `docs/MODEL_CARD.md` §11）。**当前分发版本 ADeona v1.4.0（versionCode 8）**：新增模型 5.2.0、Shizuku 权限定时自愈（GuardService 启动立即检查并每 60 秒检查通知权限/通知总开关/通知使用权/电池白名单，按需恢复并重发常驻通知）与一键修复新步骤；`release-client.yml` run `51114601567` 已发布 `client-v1.4.0 / ADeona-v1.4.0.apk`（63,864,597 B，SHA-256 `65738daad9a0a57763c6aad44462ac5c7a0fc42bf360a67eed71b8d2461b8934`）并提交 `update/client.json`（versionCode 8 / 1.4.0 / 提交 `d0ce98b`）；Pages `client.json` 已返回 1.4.0。独立 QA 结论 23 PASS / 0 FAIL / 1 WARN / 2 UNVERIFIED，见 `docs/QA_REPORT.md` §22。**在线模型更新 v5.3.3（仅模型、不升级客户端）**：GitHub Release `model-v5.3.3` 与 `update/model.json` 已指向候选 K 三资产；ADeona v1.4.0 APK 内置仍为 v5.2.0，`update/client.json` 不变。locked600 门禁因 AUC .9892 < .99 未全过（R/FPR 达标），由 lead 手动发布，阈值与评估集未改动，详情见 `docs/MODEL_CARD.md` §12 与 `docs/DATASET.md` §11.12。

## 0. 文件与职责

| 路径 | 作用 |
| --- | --- |
| [`server/feedback-worker/src/lib.js`](../server/feedback-worker/src/lib.js) | 纯函数：校验、uploader 规范化、AES-GCM、KV 信封读写、导出/确认、Bearer 鉴权 |
| [`server/feedback-worker/src/index.js`](../server/feedback-worker/src/index.js) | `fetch` 路由：`POST /v1/feedback`、`GET /v1/export`、`POST /v1/ack`、`GET /health` |
| [`server/feedback-worker/build-pages.mjs`](../server/feedback-worker/build-pages.mjs) | 把 `src/lib.js` + `src/index.js` 打成自包含的 `dist/_worker.js` 并生成 `_routes.json` |
| [`server/feedback-worker/wrangler.toml`](../server/feedback-worker/wrangler.toml) | Pages 配置：`pages_build_output_dir = "dist"`、`FEEDBACK_KV` 绑定；不含 `main` |
| [`server/feedback-worker/wrangler.worker.toml`](../server/feedback-worker/wrangler.worker.toml) | 可选的普通 Worker 部署配置（`main = "src/index.js"`）；Pages 主目标不使用 |
| [`server/feedback-worker/test/`](../server/feedback-worker/test/) | Node 内置 test runner 单测，无需安装 Wrangler |
| [`.github/workflows/deploy-feedback-worker.yml`](../.github/workflows/deploy-feedback-worker.yml) | 可选：手动触发 Pages 部署并同步 Pages secrets |
| [`.github/workflows/release-client.yml`](../.github/workflows/release-client.yml) | 手动触发：构建 APK、创建 Release、更新 `update/client.json` |
| [`ml/fetch_feedback.py`](../ml/fetch_feedback.py) | 模型侧 KV 导出/确认：Bearer 拉取加密信封落盘 `feedback/inbox`，成功后 `--ack-only` 幂等删除；`--self-test` 用本地 mock 自测 |
| [`.github/workflows/retrain-model.yml`](../.github/workflows/retrain-model.yml) | 每周/手动重训：fetch → consume → 训练/门禁 → Release/推送 → 成功 push 后 ack |
| [`scripts/release/build_and_manifest.ps1`](../scripts/release/build_and_manifest.ps1) | 本地构建（默认 Debug 签名）或接收已有 APK，生成 `update/client.json` 并暂存 APK |
| [`update/config.json`](../update/config.json) | 运行时反馈地址；当前为 `https://adeona-feedback.pages.dev/v1/feedback`（正式部署后由维护者核对） |

## 1. 数据流与协议

### 1.1 上传

- App 向 `feedbackEndpoint` 发送 JSON：`schema:"adeona-feedback-v1"`、`consent:true`、`uploader`、`clientVersion`、`modelVersion` 和 `document`（JSONL 文本，每行是一条用户显式标记的反馈）。
- `POST /v1/feedback` 是公开接口，只校验结构，不代表用户身份认证。
- 当前 App 只上传用户显式标记的三类样本：漏拦 `source:"missed_ad", label:1`；准确拦截 `source:"feedback", label:1`；误拦 `source:"feedback", label:0`。`source` 与 `label` 必须按这三类严格匹配；`label` 必须为 JSON 整数，布尔、字符串和小数均拒绝；未知 `source` 拒绝。任何一行非法（包括混合文档中的坏行）整包 4xx，不写 KV。
- 限制：请求与 `document` 均 ≤ 2 MiB；1–2000 行；`text` 非空且 ≤4000 Unicode 码点（trim 后）；uploader trim 后为空 => `"匿名"`，去控制字符/双向控制符后 ≤32 码点；未知字段丢弃。
- `uploader` 之外的元数据字段会重新规整；不会把 `consent` 或未知字段写入明文。

### 1.2 加密信封

- `FEEDBACK_AES_KEY`：标准 base64（带 padding），解码后必须恰好 32 字节。
- AES-256-GCM；每次上传生成 12 字节随机 IV；AAD 为 ASCII 字符串 `adeona-feedback-v1`；`data` 为 `base64(ciphertext || 16 字节 tag)`。
- 信封严格只有：`{v:1, id, alg:"A256GCM", iv: base64(12B), data: base64(ct||tag)}`。
- `id` 为 UTC 时间 `yyyyMMdd-HHmmss-<6 位小写 hex>`。
- 解密后明文：`{schema:"adeona-feedback-v1", uploader, clientVersion, modelVersion, receivedAt, lines:[...]}`。

### 1.3 KV 与导出

- KV key 为 `inbox:<id>`，value 是信封 JSON 字符串；写入带 `expirationTtl = 7776000`（90 天）。
- `GET /v1/export?limit=100`（`Authorization: Bearer <FEEDBACK_EXPORT_TOKEN>`）：列出 `inbox:` 前缀，跳过非法 key、坏 JSON 或非对象值，**不删除**；返回 `{items:[{key, envelope}]}`，默认 100、最大 500。
- `POST /v1/ack`（同样 Bearer）：body `{"keys":["inbox:<id>", ...]}`，校验 key 格式、去重、逐个 `delete`；幂等。模型侧对已持久化消费的 keys 与成功发布后的新 keys 分别确认（见 1.4）。
- 导出/确认接口缺少或错误的 token 返回 401，不泄露配置；Worker 不打印用户文本、密文正文、token 或密钥。

### 1.4 模型侧消费

模型侧由 `.github/workflows/retrain-model.yml` 驱动，KV 是待消费反馈的主队列，仓库只保存拉取后的**密文**信封与消费审计：

1. **拉取并分流（不确认）**：`python ml/fetch_feedback.py --no-ack --limit 100 --keys-out ml/artifacts/fetched_keys.json --consumed-keys-out ml/artifacts/fetched_consumed_keys.json` 用 `FEEDBACK_EXPORT_TOKEN` 调 `GET /v1/export`，把 `inbox:<id>` 的加密信封写入 `feedback/inbox/<yyyy>/<id>.json`。仍需本轮成功才能确认的 keys（新写入或 inbox 已有同内容文件）写入 `fetched_keys.json`；ids 已存在于 `feedback/processed/**` 或 `feedback/quarantine/**` 的 keys 写入 `fetched_consumed_keys.json`，不写回 inbox。两个文件均为纯 JSON 数组。默认 `limit=100`，最大 500（Worker 上限）；无 cursor，积压超过本轮 limit 时需后续多轮成功 ack 后继续处理。
2. **确认历史 keys**：`python ml/fetch_feedback.py --ack-only --keys-file ml/artifacts/fetched_consumed_keys.json` 在 consume 之前立即确认这些 keys。它们来自更早已成功 push 的轮次，仅因当时 ack 丢失而滞留 KV；提前确认可防止旧 key 占满导出上限、让新 key 永久饥饿。此步骤不确认 `fetched_keys.json` 中的新 keys。
3. **消费**：`ml/consume_feedback.py` 用 `FEEDBACK_AES_KEY` 临时解密、校验 schema、去重、隔离坏信封；task-18 起支持三类反馈行（漏拦 `missed_ad/label=1`、误拦 `feedback/label=0`、准确 `feedback/label=1`，同文本不同 label 整组丢弃隔离），统计含 `byClass`/`keptByLabel`；退出码 10（有效新样本 < `min_samples`）时原样保留 inbox 并优雅结束，不发布、不确认新 keys。
4. **训练与发布**：`retrain_from_feedback.py` 做三类反馈 + `ml/data/hard_cases_*.jsonl` 难例的 warm-start 微调（阈值固定基线 0.75），写入 `metrics.json`/`gate_report.json`/`threshold_scan.json`/`reported_fp_report.json`；全部门禁通过后才创建 GitHub Release、更新训练资产/`update/model.json`/`THANKS.md`，提交 `[skip ci]` 并 push 到 `main`。locked600 门禁当前（v5.0.0 基线、v5.1.0 候选 E、v5.2.0 候选 A）均未通过，因此自动流水线失败分支为开/更新 issue、不发布；v5.1.0 E 是 lead 在 v1.3.0 手动发布、v1.3.1 沿用（`docs/MODEL_CARD.md` §10），v5.2.0 A 是 lead 在 v1.4.0 手动发布（`docs/MODEL_CARD.md` §11），均未修改门禁或阈值，自动流水线仍不会放行未达标候选。
5. **确认新 keys**：只有上述 push 成功之后才运行 `python ml/fetch_feedback.py --ack-only --keys-file ml/artifacts/fetched_keys.json`，只确认仍需本轮成功的 keys。`POST /v1/ack` 幂等；重复 ack 已删除 key 返回成功且 `deleted` 不包含它。

失败语义：

- 不带 `--no-ack` 时脚本默认拉取落盘后立即 ack；workflow 使用 `--no-ack` + 历史 keys 提前 ack + 成功 push 后再确认新 keys 的模式，避免训练/发布失败时丢新反馈。
- consume exit 10、重训/门禁失败、workflow 取消、commit/push 失败时均不对本轮新 keys 执行 ack，KV 保留到下一轮；已在 processed/quarantine 中的历史 keys 可能已被第 2 步提前确认（这些内容已有成功 push 的持久记录）。
- 同 id 已出现在 `feedback/processed/**` 或 `feedback/quarantine/**` 时（上轮已消费但 ack 丢失）不再写回 inbox，而是写入 `fetched_consumed_keys.json` 并在 fetch 后、consume 前确认；这修复了“旧 key 无法 ack、占满 limit、新 key 饥饿”的闭环。不带 `--consumed-keys-out` 时脚本保持兼容，历史 keys 并入 `--keys-out`，由调用方在成功路径一并确认。inbox 已有同名文件且内容一致则跳过重写，内容不一致则 fail closed（报错且不 ack，不覆盖）。
- fetch 阶段不解密、不按解密/schema 结果自动 ack；坏信封仍落 inbox，由 consume 移入 `feedback/quarantine/<round>/` 留审计。若 `FEEDBACK_AES_KEY` 配错，所有信封会进入隔离并长期 exit 10，这是已知风险，应检查密钥并人工处理 quarantine。
- 若 push 成功但 ack 请求失败，下一轮会重新导出同批 keys；其中已落盘的 ids 命中 processed/quarantine，经 `fetched_consumed_keys.json` 在 fetch 后立即幂等确认，不再占导出名额，也不会导致训练文件重复提交。
- 模型侧只提交密文信封、统计与非明文日志；明文反馈文本不写入 git。

## 2. App 如何取得反馈地址

顺序：

1. 已缓存且仍合法的 HTTPS `feedbackEndpoint`（SharedPreferences）；
2. 否则读取 `UPDATE_BASE_URL + "config.json"`（仓库 `update/config.json`），仅接受合法 HTTPS URL，成功后缓存；
3. 拉取/解析失败或为空时，回退 `BuildConfig.FEEDBACK_ENDPOINT`（默认空）。

运行时优先 `update/config.json`，`BuildConfig.FEEDBACK_ENDPOINT` 仅回退。`adeonaUpdateBaseUrl` Gradle property 当前默认指向 Pages 的无缓存清单代理（v1.3.1 起）：

```text
https://adeona-feedback.pages.dev/update/
```

该路径支持 `config.json`、`model.json`、`client.json` 三个白名单文件，Worker 从 GitHub `main` 分支读取并返回 `Cache-Control: no-store`（失败时回退 jsDelivr）。无需再 purge jsDelivr 的 `@main` 缓存，但上游 GitHub raw 的缓存仍可能让新清单延迟数分钟（v1.3.1 发布后实测约 2–3 分钟收敛），App 不应假设推送后下一秒即刷新；旧版本 App（≤1.3.0 / v1.2.x）仍指向 jsDelivr。

## 3. 本地验证（无需 Wrangler/Cloudflare 凭据）

```powershell
node --test server/feedback-worker/test/*.mjs
# 或
cd server/feedback-worker
npm test
```

测试覆盖结构校验、uploader、AES-GCM 往返与篡改、信封字段、KV 读写、导出鉴权、ack 幂等、HTTP 路由以及构建出的 `dist/_worker.js`。构建 Pages 产物：

```powershell
cd server/feedback-worker
npm run build:pages
# 生成 dist/_worker.js 和 dist/_routes.json；dist/ 已被忽略，不进 git
```

## 4. Cloudflare Pages 部署步骤

### 4.1 准备

- Cloudflare 账号；已创建 KV namespace `FEEDBACK_KV`（当前 id `8e87289d4e6f4742a01198cbb7f39f4d`，已写入 `wrangler.toml`）。
- 本机 `npx wrangler@4 login`，或提供 `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`（拥有 Pages 编辑与 KV 绑定所需权限）。
- 页面项目名由 `wrangler.toml` 的 `name = "adeona-feedback"` 决定。首次可直接部署，或先创建项目：

```powershell
cd server/feedback-worker
npx wrangler@4 pages project create adeona-feedback --production-branch main
npm run build:pages
npx wrangler@4 pages deploy --branch main
```

部署日志会给出真实 Pages URL（通常是 `https://adeona-feedback.pages.dev`，以 Cloudflare 输出为准，不要凭猜测写入正式配置）。`wrangler.toml` 中的 `pages_build_output_dir` 会作为 Pages 配置来源；`main` 是 Workers-only 字段，已放入可选的 `wrangler.worker.toml`，因此不要用 `wrangler deploy` 部署本目录的 Pages 配置。

### 4.2 生成 AES 密钥与导出 token

`FEEDBACK_AES_KEY` 必须是 base64 编码的 32 字节随机值；`FEEDBACK_EXPORT_TOKEN` 是足够长的随机 Bearer 值。

Linux/macOS/Git Bash：

```bash
openssl rand -base64 32        # FEEDBACK_AES_KEY
openssl rand -hex 32           # FEEDBACK_EXPORT_TOKEN
```

Windows PowerShell（5.1/7 兼容）：

```powershell
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$keyBytes = New-Object byte[] 32
$rng.GetBytes($keyBytes)
[Convert]::ToBase64String($keyBytes)

$tokenBytes = New-Object byte[] 32
$rng.GetBytes($tokenBytes)
[System.BitConverter]::ToString($tokenBytes).Replace('-', '').ToLowerInvariant()
```

检查 key 解码长度必须为 32：

```powershell
[Convert]::FromBase64String('<BASE64_KEY>').Length
```

- 同一把 `FEEDBACK_AES_KEY` 必须同时配置给 Pages 和模型消费端；丢失后旧信封不可解密，v1 没有 key id，不能直接轮换。
- 不要通过命令行参数、提交、日志或聊天传递真实密钥。交互式 `wrangler pages secret put` 最安全；自动化用 Actions secret 注入。
- 当前 KV 中的信封由 Worker 自己生成；GitHub 仓库不再保存反馈信封，Worker 也不再需要 GitHub PAT。

### 4.3 设置 Pages 运行时 secrets

在 `server/feedback-worker/` 下逐个执行（交互式读取 stdin，不会把值写进文件）：

```powershell
npx wrangler@4 pages secret put FEEDBACK_AES_KEY --project-name adeona-feedback
npx wrangler@4 pages secret put FEEDBACK_EXPORT_TOKEN --project-name adeona-feedback
```

非交互环境使用 stdin 管道，确保不额外加换行（`printf` 不追加换行）：

```bash
printf '%s' "$FEEDBACK_AES_KEY" | npx --yes wrangler@4 pages secret put FEEDBACK_AES_KEY --project-name adeona-feedback
printf '%s' "$FEEDBACK_EXPORT_TOKEN" | npx --yes wrangler@4 pages secret put FEEDBACK_EXPORT_TOKEN --project-name adeona-feedback
```

PowerShell 等价写法（`Write-Output -NoEnumerate` 仍可能带换行；建议用 `cmd /c` 或 Actions 的 Bash 步骤，设置后通过 `/v1/export` 的 401/200 行为验证 token 完整）：

```powershell
$env:FEEDBACK_AES_KEY | npx wrangler@4 pages secret put FEEDBACK_AES_KEY --project-name adeona-feedback
```

设置后需要重新部署使绑定/变量生效时，重新运行 `npm run build:pages && npx wrangler@4 pages deploy --branch main`。导出分页通过 `GET /v1/export?limit=N` 控制（默认 100，最大 500），不需要额外的运行变量。

### 4.4 可选的 Actions 自动部署

`.github/workflows/deploy-feedback-worker.yml` 在 `main` 分支 push 修改 `server/feedback-worker/**` 时自动运行，也支持 `workflow_dispatch`；tag push 不触发（GitHub 对 tag 不评估 `paths`），修改该 workflow 文件本身也不自动触发，需要手动 dispatch。使用前配置仓库 secrets：

| Secret | 用途 |
| --- | --- |
| `CLOUDFLARE_API_TOKEN` | 部署 Pages、设置 secrets 的 API token |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare 账号 ID |
| `FEEDBACK_AES_KEY` | 与模型侧共享的 AES key |
| `FEEDBACK_EXPORT_TOKEN` | 模型侧导出/ack 的 Bearer token |

工作流依次跑单测、构建 `dist/`、`wrangler pages deploy --branch main`，再用 `wrangler pages secret put` 同步运行时 secrets。没有这些凭据时采用 4.1–4.3 的手动步骤即可。

### 4.5 模型重训 workflow 的 GitHub Actions secrets

`.github/workflows/retrain-model.yml` 在仓库 **Settings → Secrets and variables → Actions** 需要：

| Secret | 值 |
| --- | --- |
| `FEEDBACK_AES_KEY` | 与 Pages 相同的 base64 32 字节 AES key；只用于 consume 解密 |
| `FEEDBACK_EXPORT_URL` | `https://adeona-feedback.pages.dev` 或完整 `https://adeona-feedback.pages.dev/v1/export`（脚本两种都接受，自动补 `/v1/export`、ack 用同源 `/v1/ack`）；**当前待 lead 设置** |
| `FEEDBACK_EXPORT_TOKEN` | 与 Pages 相同的导出 Bearer token；只用于 `/v1/export` 与 `/v1/ack` |

`GITHUB_TOKEN` 由 Actions 自动注入，只需 workflow 的 `permissions: contents: write`（门禁失败 issue 另需 `issues: write`），不需要在仓库里配置 GitHub PAT，也不把 PAT 放进 Pages/Worker。`FEEDBACK_EXPORT_URL` 默认不要带 query/fragment 或内嵌凭据；脚本不读取 `update/config.json`。

## 5. 验证 Pages 服务

线上 Pages 基础地址是 `https://adeona-feedback.pages.dev`（维护者已实测）。下面用 shell 变量代表该 base；不要把他人的占位地址当成最终配置。

```bash
export WORKER_URL='https://adeona-feedback.pages.dev'
```

### 5.1 健康检查

```bash
curl -fsS "$WORKER_URL/health"
# {"ok":true}
```

`/health` 不依赖 secrets 和 KV。

### 5.2 合成反馈上传

下面会真的写入一条 KV 记录（草稿包含三条合成行：漏拦、误拦、准确拦截各一条）；验证后请按 5.3 ack 删除，避免混入训练：

```bash
curl -sS -X POST "$WORKER_URL/v1/feedback" \
  -H "Content-Type: application/json; charset=utf-8" \
  --data-binary '{"schema":"adeona-feedback-v1","consent":true,"uploader":"smoke-test","clientVersion":"1.2.0","modelVersion":"5.0.0","document":"{\"text\":\"合成验证：漏拦广告\",\"label\":1,\"source\":\"missed_ad\"}\n{\"text\":\"合成验证：误拦正常通知\",\"label\":0,\"source\":\"feedback\"}\n{\"text\":\"合成验证：准确拦截广告\",\"label\":1,\"source\":\"feedback\"}\n"}'
# {"ok":true,"id":"...","accepted":3}
```

### 5.3 导出与确认

```bash
export FEEDBACK_EXPORT_TOKEN='<运行时 token；不要提交到仓库>'
curl -fsS -H "Authorization: Bearer $FEEDBACK_EXPORT_TOKEN" "$WORKER_URL/v1/export?limit=100"
# {"items":[{"key":"inbox:<id>","envelope":{...}}]}
```

核对信封键只有 `v,id,alg,iv,data`，不应含明文 `text`。确认后在模型侧实际删除；单独手工测试时：

```bash
curl -fsS -X POST "$WORKER_URL/v1/ack" \
  -H "Authorization: Bearer $FEEDBACK_EXPORT_TOKEN" \
  -H "Content-Type: application/json" \
  --data-binary '{"keys":["inbox:<id>"]}'
```

预期：`POST /v1/feedback` 接受漏拦 `missed_ad/1`、准确 `feedback/1`、误拦 `feedback/0` 以及三者的混合文档；对未知 `source`、`missed_ad` 的 `label != 1`、`feedback` 的 `label` 非整数 `0/1`（如 `2`、`true`、`"0"`、`0.5`）、`consent != true`、任意混合坏行返回 4xx 且 KV 不新增；缺/错 Bearer 的 export/ack 返回 401；`GET /health` 无 secrets 也能 200。

## 6. 发布真实 feedbackEndpoint

当前 `update/config.json` 已填写：

```json
{"feedbackEndpoint": "https://adeona-feedback.pages.dev/v1/feedback"}
```

上线或更换域名后，确认该地址指向实际 Pages 部署并通过第 5 节验证；如果项目域名变化，把真实 `https://<your-project>.pages.dev/v1/feedback` 写入该字段，提交并推送 `main`。不要把占位地址或 `localhost` 提交为最终值。只改 `feedbackEndpoint`，保留其它字段。

```bash
git add update/config.json
git commit -m "chore: configure feedback endpoint"
git push origin main
```

v1.3.1 起的 App 默认读取 `https://adeona-feedback.pages.dev/update/config.json`，该代理返回 `Cache-Control: no-store`，无需刷新 jsDelivr CDN（上游 GitHub raw 缓存可能延迟数分钟）。旧版本 App（≤1.3.0）读取 jsDelivr；若需兼容旧版，可额外尝试 `curl -fsS "https://purge.jsdelivr.net/gh/kaixuanjun/ADeona@main/update/config.json"`，但实测该 purge 可能不生效，故仅作为历史版本的尽力操作。设备本地已缓存的旧 feedbackEndpoint 属于旧版本行为，升级到 v1.3.1 后使用新代理。

## 7. 本地生成 update/client.json

`scripts/release/build_and_manifest.ps1`：

- 不传 `-ApkPath` 时执行 `gradlew --no-daemon :app:assembleDebug`（本地调试签名）；
- 传 `-ApkPath` 时跳过 Gradle，直接使用已有 APK（发布用 APK 应由 Actions 构建，或使用相同固定 release keystore 签名）；
- 计算 SHA-256/字节数；可复制 APK 到 `dist/release/ADeona-v<version>.apk`；
- 写 `update/client.json`；不创建 Release、不 push。

```powershell
pwsh -File scripts/release/build_and_manifest.ps1 -Notes "ADeona v1.2.0"

pwsh -File scripts/release/build_and_manifest.ps1 `
  -ApkPath .\dist\ADeona-v1.2.0-debug.apk `
  -Notes "ADeona v1.2.0"
```

参数：`-Version`/`-VersionCode` 默认读 `app/build.gradle.kts`，覆盖时须与 APK 内元数据一致（不一致仅 warning）；`-OutputPath` 默认 `update/client.json`；`-StageDir` 默认 `dist/release`，`-SkipStage` 关闭暂存；`-PublishedAt` 留空用 UTC；`-Force` 允许降级/同 versionCode 换 versionName；同版本重跑更新 SHA-256 默认允许。APK 约 70 MB，只作为 Release asset，不进 git。本地脚本默认产生 Debug 签名 APK，不能与 Actions 的固定 release 签名混用为在线升级包；面向已安装用户的发布应运行第 8 节 workflow，或用 `-ApkPath` 传入相同 release keystore 签名的 APK。

手工发布（需已安装 `gh` 并登录）：

```powershell
gh release create client-v1.2.0 .\dist\release\ADeona-v1.2.0.apk `
  --title "ADeona v1.2.0" --notes-file .\release-notes.txt
git add update/client.json
git commit -m "chore(release): publish client manifest for v1.2.0 [skip ci]"
git push origin main
```

`apkUrl` 必须与 Release tag `client-v<version>` 和 asset 文件名 `ADeona-v<version>.apk` 完全一致。

## 8. 用 GitHub Actions 发布客户端 APK

`.github/workflows/release-client.yml` 仅 `workflow_dispatch`，权限 `contents: write`。发布前在仓库 **Settings → Secrets and variables → Actions** 配置固定 release keystore：

| Secret | 用途 |
| --- | --- |
| `ADEONA_KEYSTORE_BASE64` | 固定 release keystore（JKS）的 base64 文本；workflow 解码到 `$RUNNER_TEMP/adeona-release.jks`（权限 600，结束时清理） |
| `ADEONA_KEYSTORE_PASSWORD` | keystore 密码，传给 Gradle 的环境变量 `ADEONA_KEYSTORE_PASSWORD` |
| `ADEONA_KEY_ALIAS` | release key alias，传给 `ADEONA_KEY_ALIAS` |
| `ADEONA_KEY_PASSWORD` | release key 密码，传给 `ADEONA_KEY_PASSWORD` |

四个 secret 均为必填：workflow 在任一缺失、base64 解码为空、或 `keytool` 用密码/alias 校验失败时直接失败，**不会回退到 debug 签名**。`ADEONA_KEYSTORE_PATH` 由 workflow 固定为 `$RUNNER_TEMP/adeona-release.jks`，无需配置 secret。`app/build.gradle.kts` 从这四个环境变量创建 release signingConfig；本地未提供时回退 debug，CI 构建步骤会先检查 keystore 存在与变量非空再执行 `:app:assembleRelease`。固定 keystore 必须离线备份并限制访问：丢失后已安装用户不能接受同包名的新签名 APK。

1. Actions → **Release Client APK** → Run workflow，分支 `main`。
2. 输入：`version` 可留空（从 `app/build.gradle.kts` 读取 `versionName`/`versionCode`；填写则为校验值，必须一致，可用前导 `v`）；`notes` 留空为 `ADeona v<version>`。
3. workflow：检出 main；JDK 17 Temurin + Android SDK Platform 34/Build-Tools 34.0.0；校验并解码上述 4 个签名 secrets 到 `$RUNNER_TEMP/adeona-release.jks`，用 `keytool` 校验 alias/密码；运行 `./gradlew --no-daemon :app:assembleRelease`；复制 `app/build/outputs/apk/release/app-release.apk` 为 `dist/release/ADeona-v<version>.apk`；计算 SHA-256/大小；生成 `update/client.json`；`gh release create` 或已存在时 `gh release upload --clobber` 创建 `client-v<version>`；用 bot 提交 `update/client.json`（含 `[skip ci]`），rebase 后推送 main；尽力 purge jsDelivr（失败仅 warning）；最后在 `if: always()` 步骤删除解码后的 keystore。

`update/client.json` 结构：

```json
{
  "versionCode": 4,
  "versionName": "1.2.0",
  "apkUrl": "https://github.com/kaixuanjun/ADeona/releases/download/client-v1.2.0/ADeona-v1.2.0.apk",
  "sha256": "[64-char lowercase hex]",
  "sizeBytes": 0,
  "notes": "ADeona v1.2.0",
  "publishedAt": "2026-12-22T03:04:05Z"
}
```

`sizeBytes` 为实际构建值；`apkUrl` 由当前 `GITHUB_REPOSITORY` 生成。版本保护：低于已有 `versionCode` 或同 code 改 name 会失败；同版本重跑允许覆盖同名 asset 并更新哈希与时间（固定 release keystore 保持签名一致，但构建产物不保证字节级可复现）。分支保护不允许 bot 推 main 时，需要管理员放行或手工合入 manifest。v1.3.1 起清单通过 Pages `/update/` 无缓存代理读取，不再依赖 jsDelivr 缓存刷新。

## 9. 端到端上线顺序

以下需要账号权限，本文不自动执行。维护者已确认：KV namespace 创建并绑定（含 id `8e87289d4e6f4742a01198cbb7f39f4d`）、Pages 部署与运行时 secrets、`/v1/feedback` + `/v1/export` + 解密 + `/v1/ack` 线上验证、`update/config.json` 填 `https://adeona-feedback.pages.dev/v1/feedback`。仍待完成：把本分支改动推到 `main`、设置 GitHub Actions 的模型侧 secrets（`FEEDBACK_EXPORT_URL` 待 lead 设置，`FEEDBACK_EXPORT_TOKEN`/`FEEDBACK_AES_KEY` 与 Pages 对齐）、首次真实重训。列表保留为完整上线清单：

1. [ ] 确认 GitHub 公共仓库 `kaixuanjun/ADeona` 的 main 已包含本分支改动。
2. [ ] 生成并备份 AES key、export token；同一 AES key 配置给 Pages 与模型消费端；确认模型侧 `FEEDBACK_EXPORT_URL`/`FEEDBACK_EXPORT_TOKEN`/`FEEDBACK_AES_KEY` 三个 GitHub Actions secrets 已设置且名称一致。
3. [ ] 确认 Pages 项目 `adeona-feedback` 与 `FEEDBACK_KV` 绑定（id 已在 `wrangler.toml`，线上已确认）。
4. [ ] 构建 `dist/` 并部署 Pages；设置 Pages secrets `FEEDBACK_AES_KEY`、`FEEDBACK_EXPORT_TOKEN`（线上已确认）。
5. [ ] 用 `/health`、合成 POST、带 token 的 export/ack 验证；确认 KV 有 `inbox:<id>` 加密信封、无明文（维护者已实测；合成样本应 ack 删除）。
6. [ ] 核对 `update/config.json` 的反馈地址（当前已填写 `https://adeona-feedback.pages.dev/v1/feedback`）与已部署 Pages 一致，并确认可匿名访问（已确认，勿覆盖该文件）。
7. [ ] 配置 `ADEONA_KEYSTORE_BASE64`/`ADEONA_KEYSTORE_PASSWORD`/`ADEONA_KEY_ALIAS`/`ADEONA_KEY_PASSWORD` 四个 GitHub Actions secrets（固定 release keystore 离线备份），运行 **Release Client APK**；确认 workflow 输出的是 release 签名（不是 debug 回退），且已安装客户端可升级；确认 Release asset、`update/client.json`、`apkUrl` 可匿名访问。
8. [ ] 安装 App，实际标记一条漏拦并上传；确认接收入库、模型 fetch/consume/quarantine、训练、成功 push 后 ack、最终删除；至少 20 条去重后的新有效样本才会触发生成，阈值不足会 exit 10 并保留 KV。
9. [ ] 如需 Actions 自动部署 Pages，设置 `CLOUDFLARE_API_TOKEN`/`CLOUDFLARE_ACCOUNT_ID`/`FEEDBACK_AES_KEY`/`FEEDBACK_EXPORT_TOKEN`；手动 `wrangler pages deploy` 不依赖这组 Actions secrets。

## 10. 故障排查

| 现象 | 原因/处理 |
| --- | --- |
| `/health` 200，但 POST 500 `server_misconfigured` | Pages 缺 `FEEDBACK_AES_KEY` 或 key 非 32 字节 base64，或 `FEEDBACK_KV` 绑定未生效。查 Pages 项目 secrets 与部署配置；重新部署 |
| POST 500 `storage_error` | KV `put` 失败/绑定 id 错误/账户权限。查 Pages 绑定和 KV namespace id |
| POST 400 `invalid_source`/`invalid_label`/`invalid_line_*` | 未知 `source`、`missed_ad` 的 `label != 1`、`feedback` 的 `label` 非整数 `0/1`（含布尔/字符串/小数）、坏 JSON 或对象；只上传 App 导出的显式标记行（漏拦 `missed_ad/1`、准确 `feedback/1`、误拦 `feedback/0`） |
| POST 400 `text_too_long`/`too_many_lines`；413 | text >4000 码点、>2000 行、body/document >2 MiB；拆批 |
| `/v1/export` 401 | 缺/错 `FEEDBACK_EXPORT_TOKEN`（模型侧 secret 名需对齐）；export/ack 均需 Bearer |
| `/v1/ack` 400 | keys 必须严格 `{keys:[...]}`，`inbox:` 开头的合法 UTC id，最多 500；不要提交明文 key |
| `fetch_feedback.py` 退出码 2 | 缺少/非法 `FEEDBACK_EXPORT_URL` 或 `FEEDBACK_EXPORT_TOKEN`；在 GitHub Actions secrets 设置 `https://adeona-feedback.pages.dev`（或完整 `/v1/export`）与导出 token，不要带 query/fragment/凭据 |
| `fetch_feedback.py` 退出码 1、HTTP 401 | 导出 token 与 Pages `FEEDBACK_EXPORT_TOKEN` 不一致；重设仓库 secret，KV 不会被 ack |
| `fetch_feedback.py` 报 `inbox conflict for <id>` | 仓库 inbox 已有同名但不同的信封；脚本不覆盖、不 ack。人工核对来源后再处理，勿盲目删除 |
| push 成功但 ack 步骤失败 | 检查模型侧 `FEEDBACK_EXPORT_TOKEN`/URL；KV 保留旧 keys，下一轮重新导出后，命中 processed/quarantine 的 keys 经 `fetched_consumed_keys.json` 在 fetch 后立即幂等 ack，不再占导出名额，也不会重复提交训练文件 |
| 模型导出为空但刚上传 | KV 有最终一致性；稍后重试 `GET /v1/export`，确认模型 URL（导出地址而非反馈地址）与 token |
| 模型每轮只处理 100 条 | workflow fetch 使用 `--limit 100`（Worker 默认，最大可调 500，需评估响应内存）；成功 ack 后下一轮继续取剩余项。低于 `min_samples` 时本轮新 keys 不 ack（已消费的历史 keys 会经分流文件提前确认），避免丢新数据 |
| App 使用旧地址/旧清单 | 先确认构建产物走 `https://adeona-feedback.pages.dev/update/`（v1.3.1+）；`curl https://adeona-feedback.pages.dev/update/{config,model,client}.json` 核对清单；旧版本（≤1.3.0）受 jsDelivr `@main` 缓存影响，需升级 APK 或手动安装 |
| App 检查不到新版本 | `versionCode` 未高于设备、`apkUrl`/asset/tag 不一致；核对 Release 与 `update/client.json` |
| `wrangler pages deploy` 报配置错误 | 确认在 `server/feedback-worker/` 运行，先 `npm run build:pages`；`wrangler.toml` 不应有 `main`；主目标是 Pages，不是 `wrangler deploy` |

## 11. 安全与风险

- `POST /v1/feedback` 公开且无应用级身份认证，任何人可提交结构合法的样本；当前只有结构与标签校验，滥用时可加 Cloudflare 速率限制/WAF，不要误当成认证。
- Pages 运行时只持有 AES key、export token 和 KV 绑定，**不持有 GitHub PAT**，仓库公开不泄露 PAT。`FEEDBACK_AES_KEY` 与 `FEEDBACK_EXPORT_TOKEN` 一旦泄露，前者可解密历史信封，后者可导出/删除信封；按最小权限保存并设置 Cloudflare API token 权限。
- `FEEDBACK_EXPORT_TOKEN` 只应在模型 workflow 与 Pages 间共享；不要放进 App、仓库或日志。
- KV key 90 天过期；模型未及时消费的信封会过期消失；导出/ack 流程需监控阈值与积压。
- AES key 与 export token 分开：前者 base64 32 字节，后者任意足够长随机值；不要混用。
- 在线发布 APK 必须由固定 release keystore 签名：`.github/workflows/release-client.yml` 缺少任一签名 secret 或校验失败会直接终止，不回退 debug；本地脚本默认仍输出 debug 签名，只用于本地测试。release keystore 与四个 secrets 由维护者离线备份并限制访问；丢失 keystore 后已安装用户不能接受同包名的新签名 APK。Release asset 公开；仓库不提交 APK 或 keystore。
- 本次未执行外部部署与推送；线上 URL、secrets 和 Actions 可用性需要维护者验证后再写回真实配置。
