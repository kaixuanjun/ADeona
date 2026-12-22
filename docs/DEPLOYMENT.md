# ADeona 发布与反馈后端部署指南

本文覆盖两件互相独立、但都依赖 GitHub 仓库的发布链路：

1. **反馈后端**：Android App → Cloudflare Worker（校验 + AES-256-GCM 加密）→ GitHub Contents API → `feedback/inbox/<yyyy>/<id>.json`，由模型侧消费。
2. **客户端发布**：手工触发或本地脚本构建 Debug APK → GitHub Release（`client-v<version>`）→ 更新仓库里的 `update/client.json`，App 再读取它检查更新。

当前仓库只包含代码、workflow、本地脚本和本说明，**尚未部署 Worker、创建 Release 或推送提交**。需要账号权限的步骤用 `<...>` 占位；最终配置中不要保留假 URL。

## 0. 当前状态与文件

| 路径 | 作用 |
| --- | --- |
| [`server/feedback-worker/`](../server/feedback-worker/) | Worker 源码、`wrangler.toml`、`.dev.vars.example` 和 Node 单测 |
| [`server/feedback-worker/src/lib.js`](../server/feedback-worker/src/lib.js) | 校验、uploader 规范化、AES-GCM、GitHub Contents API、冲突重试等纯函数 |
| [`server/feedback-worker/src/index.js`](../server/feedback-worker/src/index.js) | `POST /v1/feedback` 与 `GET /health` 路由 |
| [`.github/workflows/release-client.yml`](../.github/workflows/release-client.yml) | 手动触发：构建 APK、创建 Release、更新 `update/client.json` |
| [`.github/workflows/deploy-feedback-worker.yml`](../.github/workflows/deploy-feedback-worker.yml) | 可选：通过 `wrangler-action` 部署并同步 Worker secrets |
| [`scripts/release/build_and_manifest.ps1`](../scripts/release/build_and_manifest.ps1) | 本地构建或接收已有 APK，生成 `update/client.json` 并暂存发布用 APK |
| [`update/config.json`](../update/config.json) | 运行时配置；当前故意为 `{"feedbackEndpoint":""}`，部署完成后填真实地址 |
| [`update/client.json`](../update/client.json) | 首次 Release 后由 workflow / 本地脚本生成，当前不存在 |

协议细节见 [`server/feedback-worker/README.md`](../server/feedback-worker/README.md)。

## 1. 数据流与密钥边界

### 反馈上传

- App 在用户主动标记漏拦并点击上传后，向 `feedbackEndpoint` 发送 JSON。请求包含 `schema:"adeona-feedback-v1"`、`consent:true`、`uploader`、`clientVersion`、`modelVersion` 和 `document`（已标记漏拦的 JSONL 文本）。
- Worker 只接受 `source:"missed_ad"` 且 `label:1` 的 JSONL 行，整包校验失败会返回非 2xx，不写入 GitHub；未知字段不会透传。
- Worker 用 `FEEDBACK_AES_KEY`（base64 编码的 32 字节）做 AES-256-GCM 加密：
  - 12 字节随机 IV，每次请求重新生成；
  - AAD 为 UTF-8 字符串 `adeona-feedback-v1`；
  - 密文为 `ciphertext || 16 字节 tag`，与 `iv` 一起使用标准 base64；
  - 信封为 `{v,id,alg:"A256GCM",iv,data}`，`id` 为 UTC 时间 `yyyyMMdd-HHmmss-<6 位小写 hex>`；
  - 明文为 `{schema,uploader,clientVersion,modelVersion,receivedAt,lines:[...]}`。
- Worker 通过 GitHub Contents API `PUT` 写入 `feedback/inbox/<yyyy>/<id>.json`。`<yyyy>` 取自 UTC 的 `id`。409/422 冲突时换新的随机 `id` 和 IV 重试，最多 3 次（共 4 次尝试）。
- Worker 不输出请求正文、用户文本、token 或 GitHub 响应体到日志。

GitHub 仓库是公开的；明文反馈只在 Worker 内存和模型 workflow 运行期短暂存在。请不要把明文反馈、AES 密钥或 PAT 提交进仓库。

### App 如何取得反馈地址

客户端代码（`UpdateManager` / `UpdateParsers`）的解析顺序是：

1. 已缓存的 `feedbackEndpoint`（成功解析后会写入本地 SharedPreferences）；
2. 没有缓存时，拉取 `UPDATE_BASE_URL + "config.json"`，即仓库的 `update/config.json`，只接受合法的 HTTPS URL，成功后缓存；
3. 拉取或解析失败（包括 `feedbackEndpoint` 为空）时，回退到 `BuildConfig.FEEDBACK_ENDPOINT`，其默认值为空字符串。

也就是说，**运行时优先读 `update/config.json`，`BuildConfig.FEEDBACK_ENDPOINT` 仅作回退**；用户设备一旦缓存了有效地址，后续不会自动重新拉取，调试/更换地址时需要清除 App 数据。更新源默认由 Gradle property `adeonaUpdateBaseUrl` 决定，默认值为：

```text
https://raw.githubusercontent.com/kaixuanjun/ADeona/main/update/
```

该 property 位于 [`app/build.gradle.kts`](../app/build.gradle.kts)，本文档不修改它。

## 2. 前置条件

- GitHub 仓库：默认 `kaixuanjun/ADeona`，默认分支 `main`，公开可见。
- 能在该仓库创建 Release、推送提交和管理 Actions secrets 的权限。
- Cloudflare 账号；能用 Wrangler 部署 Workers。建议先开通 Workers 子域（默认 `*.workers.dev`）。
- 本地/CI：Node.js 20+（本项目测试使用 Node 24，workflow 使用 Node 22）、JDK 17 或 21、Android SDK Platform 34 / Build-Tools 34.0.0 / Platform-Tools（仅构建 APK 时需要）。
- 已安装 GitHub CLI `gh`（只有本地手工创建 Release 时需要；GitHub Actions runner 已自带）。
- 不要把任何密钥写入 `.dev.vars.example`、workflow、`wrangler.toml` 或文档。Worker 目录的 `.gitignore` 已忽略 `.dev.vars*`、`.wrangler/`、`node_modules/`。

## 3. 创建并推送 GitHub 仓库

若仓库尚未创建（当前工作副本可能没有 `.git`）：

```powershell
git init -b main
git add .
git commit -m "chore: import ADeona project"
git remote add origin https://github.com/kaixuanjun/ADeona.git
git push -u origin main
```

注意事项：

- `.gitignore` 排除了 `build/`、`**/build/`、`dist/`、`artifacts/`、`local.properties` 等；仍请在提交前用 `git status --short` 检查，确保没有 APK（约 70 MB）、`local.properties`、`.dev.vars`、token 或用户反馈明文进入仓库。
- 仓库必须是公开的（与 `update/*` 和 Release asset 的匿名下载方式一致）。
- 在 GitHub 仓库的 **Settings → Actions → General** 中确保 Actions 可用，并允许 workflow 使用 `contents: write`（workflow 已声明该权限；若组织策略限制了默认权限，需要管理员放开）。
- 若 `main` 有分支保护，需要允许 GitHub Actions（或 `github-actions[bot]`）推送到 `main`，否则 workflow 最后推送 `update/client.json` 会失败；也可以由维护者手工合入该改动。

## 4. 生成并保存 FEEDBACK_AES_KEY

`FEEDBACK_AES_KEY` 必须是 **base64 编码的 32 字节随机值**。生成方式（任选其一）：

Linux / macOS / Git Bash：

```bash
openssl rand -base64 32
```

Windows PowerShell（兼容 PowerShell 5.1 与 7）：

```powershell
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$keyBytes = New-Object byte[] 32
$rng.GetBytes($keyBytes)
[Convert]::ToBase64String($keyBytes)
```

检查解码长度（把 `<BASE64_KEY>` 换成本地保存的值，不要把真实值发到聊天或提交）：

```powershell
[Convert]::FromBase64String('<BASE64_KEY>').Length   # 必须是 32
```

保存要求：

- 存入 GitHub Actions secret：`FEEDBACK_AES_KEY`；
- 通过 `wrangler secret put FEEDBACK_AES_KEY` 写入 Worker；
- 模型消费端（`ai-model` 的 workflow / 运行环境）必须使用**同一把密钥**，否则无法解密 inbox。密钥的 secret 名称和消费权限需与模型侧维护者对齐。
- 丢失密钥后，已写入 inbox 的旧信封无法再解密；v1 信封没有 key id，当前实现不支持多把密钥同时解密。不要在发布后随意轮换；若必须轮换，先与模型侧约定保留旧密钥完成历史数据迁移。
- 不要通过命令行参数传递密钥（会进入 shell 历史或进程列表）；交互式 `wrangler secret put` 或 CI secret 注入更合适。

## 5. 创建 Worker 用的 GitHub PAT

1. 打开 GitHub **Settings → Developer settings → Personal access tokens → Fine-grained tokens**，新建 token。
2. Resource owner 选择仓库所属账号；**Only select repositories** 只选 `ADeona`。
3. Repository permissions：**Contents: Read and write**（读取/创建分支内容）；Metadata 会自动获得只读权限。无需给 Actions、Secrets 等其他权限。
4. 设置合理过期时间，生成后立即保存到密码库。
5. 它只用于 Worker 的 `GITHUB_TOKEN` secret；不要与 Cloudflare API token 混用。

若仓库的 `main` 有保护规则，确保该 PAT 对应用户有提交到 `main` 的权限，或允许对应账号绕过；否则 Contents API 会返回 403/409，Worker 对外表现为 `502 github_upload_failed` 或重试耗尽后的 `502 github_conflict`。

## 6. 本地验证并部署 Worker

### 6.1 运行单测

在仓库根目录执行（不需要安装 Wrangler，也不需要 Cloudflare 凭据）：

```powershell
node --test server/feedback-worker/test/*.mjs
```

当前基线是 **38 tests / 38 pass / 0 fail**。若在 Linux shell 中运行，同样使用该命令（glob 由 Node 展开）。

### 6.2 手动用 Wrangler 部署

```powershell
cd server/feedback-worker
npx wrangler@4 login
npx wrangler@4 deploy
```

部署成功后，Wrangler 会输出 Worker 地址，形如：

```text
https://adeona-feedback.<your-workers-subdomain>.workers.dev
```

这是**占位示例**，真实地址以部署日志/Cloudflare 控制台为准；不要把它写死在本仓库的默认配置中。

### 6.3 设置 Worker secrets

在 `server/feedback-worker/` 目录逐个执行（命令会交互式提示输入值；仓库不会保存这些值）：

```powershell
npx wrangler@4 secret put GITHUB_TOKEN      # 第 5 步创建的 fine-grained PAT
npx wrangler@4 secret put FEEDBACK_AES_KEY  # 第 4 步生成的 base64 32 字节密钥
npx wrangler@4 secret put FEEDBACK_REPO     # 例：kaixuanjun/ADeona
npx wrangler@4 secret put FEEDBACK_BRANCH   # 例：main
```

- Worker 代码中 `GITHUB_TOKEN` 必填；`FEEDBACK_AES_KEY` 必填且必须恰好解码为 32 字节。
- `FEEDBACK_REPO` 缺省为 `kaixuanjun/ADeona`，`FEEDBACK_BRANCH` 缺省为 `main`；仍建议按上表显式设置，避免部署后误写到别的仓库或分支。
- 用 `npx wrangler@4 secret list` 可以核对**名称**（不会显示值）；不要用 `wrangler deploy` 覆盖 secrets，secrets 在 Worker 上独立持久化。

本地开发时可以把 `.dev.vars.example` 复制为 `.dev.vars` 并填入测试值，再用 `npx wrangler@4 dev` 调试；`.dev.vars` 已被忽略，绝不能提交。注意 `wrangler dev` 若使用真实 PAT，会真的向 GitHub 写文件，建议使用测试仓库或隔离分支。

### 6.4 可选的 Actions 自动部署

[`.github/workflows/deploy-feedback-worker.yml`](../.github/workflows/deploy-feedback-worker.yml) 仅支持 `workflow_dispatch`，由维护者手动触发。使用前配置：

| 仓库配置 | 类型 | 内容 |
| --- | --- | --- |
| `CLOUDFLARE_API_TOKEN` | Actions secret | 具备部署 Workers 权限的 Cloudflare API token（可直接使用 Cloudflare 的 “Edit Cloudflare Workers” 模板） |
| `CLOUDFLARE_ACCOUNT_ID` | Actions secret | Cloudflare 账号 ID |
| `FEEDBACK_AES_KEY` | Actions secret | 第 4 步的 32 字节 base64 密钥 |
| `FEEDBACK_REPO_TOKEN` | Actions secret | 第 5 步的 fine-grained PAT（Contents: Read and write） |
| `FEEDBACK_REPO` | Actions **variable**，可选 | 缺省 `kaixuanjun/ADeona` |
| `FEEDBACK_BRANCH` | Actions **variable**，可选 | 缺省 `main` |

为什么叫 `FEEDBACK_REPO_TOKEN`：GitHub Actions 里 `GITHUB_TOKEN` 是内置名称，不能再作为同名 repository secret 使用。workflow 会在部署后把 `FEEDBACK_REPO_TOKEN` 以 **Worker secret 名 `GITHUB_TOKEN`** 写入 Worker；同时写入 Worker 的 `FEEDBACK_AES_KEY`、`FEEDBACK_REPO`、`FEEDBACK_BRANCH`。

触发路径：Actions → **Deploy Feedback Worker** → Run workflow。workflow 先检查必需 secret 是否存在，用 `cloudflare/wrangler-action@v3` 执行 `wrangler deploy`，再通过 `wrangler secret bulk` 同步四个 Worker secret。没有 Cloudflare 凭据时，使用 6.2/6.3 的手动步骤即可。

## 7. 验证 Worker

### 7.1 健康检查

```bash
curl -fsS "https://<your-worker-url>/health"
# => {"ok":true}
```

### 7.2 用合成数据走一遍上传

下面的 `text` 是合成测试内容，不包含真实通知。**这会真的在 inbox 生成一个加密文件**；如不希望保留，可在验证后按仓库策略清理。

```bash
curl -sS -X POST "https://<your-worker-url>/v1/feedback" \
  -H "Content-Type: application/json; charset=utf-8" \
  -H "Accept: application/json" \
  --data-binary @- <<'JSON'
{"schema":"adeona-feedback-v1","consent":true,"uploader":"smoke-test","clientVersion":"1.2.0","modelVersion":"5.0.0","document":"{\"text\":\"合成验证：限时促销\",\"label\":1,\"source\":\"missed_ad\",\"app\":\"Synthetic\",\"package\":\"com.example.synthetic\",\"score\":0.42,\"timestamp\":1790000000000,\"model_version\":\"5.0.0\",\"notification_id\":1}\n"}
JSON
```

成功响应形如：

```json
{"ok":true,"id":"20261222-110000-ab12cd","accepted":1}
```

然后在 GitHub 仓库确认出现 `feedback/inbox/<yyyy>/<id>.json` 提交（分支由 `FEEDBACK_BRANCH` 决定）。文件内容是加密信封，不应包含明文 `text`。也可以检查：

- 缺少/空白 `uploader` 的请求在解密后应为 `"匿名"`；
- `source` 不是 `missed_ad`、`label` 不是 `1`、`consent` 不是 `true` 或混合文档的请求应返回 4xx，且 GitHub 中没有新文件；
- `GET /health` 不依赖 secrets 也能返回 200。

Node 单测已经用 mock fetch 覆盖了以上逻辑（包括加密信封字段、AAD、路径格式和 409/422 重试），不需要真实 GitHub token。

## 8. 发布真实的 feedbackEndpoint

当前 [`update/config.json`](../update/config.json) 故意保留为空：

```json
{
  "feedbackEndpoint": ""
}
```

Worker 部署并验证通过后，把真实地址写入该文件（下面 `<your-worker-url>` 仅是占位，不能原样提交为最终配置）：

```json
{
  "feedbackEndpoint": "https://<your-worker-url>/v1/feedback"
}
```

要求：

- 必须是 HTTPS，路径为 `/v1/feedback`；
- 不要写假 URL 或 `localhost`；
- 只修改 `feedbackEndpoint` 字段，保留其它 JSON 格式；
- 提交并推送（`[skip ci]` 可选，仅修改配置不会触发本仓库的发布 workflow）：

```bash
git add update/config.json
git commit -m "chore: configure feedback endpoint"
git push origin main
```

App 的 `UPDATE_BASE_URL` 默认指向 `https://raw.githubusercontent.com/kaixuanjun/ADeona/main/update/`，因此会读取这里。`raw.githubusercontent.com` 可能有缓存延迟；如果此前已经解析并缓存了旧的 `feedbackEndpoint`，设备会继续使用缓存值，需要清除 App 数据或发布新配置键后才能重新拉取（当前代码没有远程刷新缓存的逻辑）。

## 9. 本地生成 update/client.json（可选）

[`scripts/release/build_and_manifest.ps1`](../scripts/release/build_and_manifest.ps1) 可以：

- 不给 `-ApkPath` 时，执行 `gradlew --no-daemon :app:assembleDebug`（不会修改 `app/**` 源码）；
- 给 `-ApkPath` 时，跳过 Gradle，直接使用已有 APK；
- 计算 SHA-256 与字节数；
- 把 APK 复制为 `dist/release/ADeona-v<version>.apk`（可用 `-SkipStage` 关闭）；
- 写入 `update/client.json`。

从仓库根目录运行：

```powershell
# 默认：构建 Debug APK，默认读取 app/build.gradle.kts 的版本，写入 update/client.json
pwsh -File scripts/release/build_and_manifest.ps1 -Notes "ADeona v1.2.0"

# 使用已有 APK（不再运行 Gradle）
pwsh -File scripts/release/build_and_manifest.ps1 `
  -ApkPath .\dist\ADeona-v1.2.0-debug.apk `
  -Notes "ADeona v1.2.0"

# 可选覆盖 owner/repo/version/versionCode；务必保证覆盖值与 APK 内元数据一致
pwsh -File scripts/release/build_and_manifest.ps1 `
  -ApkPath .\dist\ADeona-v1.2.0-debug.apk `
  -Owner kaixuanjun -Repo ADeona `
  -Version 1.2.0 -VersionCode 4 `
  -OutputPath update/client.json `
  -StageDir dist/release
```

参数说明：

- `-ApkPath`：已有 APK 路径；提供后跳过构建。必须是扩展名 `.apk` 的非空文件。
- `-Version`：覆盖 manifest 的 `versionName`（会去掉前导 `v`）并用于文件名/URL；与 `app/build.gradle.kts` 不一致时会打印 warning。默认读取 Gradle。
- `-VersionCode`：覆盖 manifest 的 `versionCode`；默认读取 Gradle。合法范围为 1–2100000000。
- `-Notes`：写入 `notes`；留空时为 `ADeona v<version>`。
- `-PublishedAt`：ISO-8601；留空时使用当前 UTC 时间（`...Z`）。
- `-Owner` / `-Repo`：默认 `kaixuanjun` / `ADeona`。
- `-OutputPath`：默认仓库根目录的 `update/client.json`。
- `-StageDir` / `-SkipStage`：发布用 APK 暂存目录，默认 `dist/release`；`dist/` 已被 `.gitignore` 忽略。
- `-Force`：允许覆盖同 `versionCode` 但 SHA-256 不同的 APK，或降级 `versionCode`。默认会拒绝，避免已发布版本被悄悄替换。

脚本**只写 manifest 和本地暂存 APK，不会创建 Release、不会 push**。手工发布时先上传 Release asset，再提交 manifest：

```powershell
gh release create client-v1.2.0 .\dist\release\ADeona-v1.2.0.apk `
  --title "ADeona v1.2.0" --notes-file .\release-notes.txt
git add update/client.json
git commit -m "chore(release): publish client manifest for v1.2.0 [skip ci]"
git push origin main
```

`apkUrl` 必须与 Release tag 和 asset 文件名完全一致；上面的脚本假设 tag 为 `client-v<version>`、asset 为 `ADeona-v<version>.apk`。

## 10. 用 GitHub Actions 发布客户端 APK

[`.github/workflows/release-client.yml`](../.github/workflows/release-client.yml) 仅由 `workflow_dispatch` 触发，权限为 `contents: write`：

1. Actions → **Release Client APK** → Run workflow，分支选 `main`。
2. 输入（均可留空）：
   - `version`：可选的版本校验值。留空时从 `app/build.gradle.kts` 读取 `versionName`；填写时（允许前导 `v`）必须与该 `versionName` 一致，否则 workflow 失败，避免 APK 内版本与发布标签/Manifest 不一致。要发布新版本，先更新 `app/build.gradle.kts` 的 `versionName` 和 `versionCode` 并提交。
   - `notes`：Release 说明，同时写入 `update/client.json` 的 `notes` 和 GitHub Release 正文；留空时为 `ADeona v<version>`。
3. workflow 执行：
   - `actions/checkout@v4` 检出的 **main** 代码（即使从别的分支触发，构建和提交都针对 main）；
   - JDK 17（Temurin）+ Android SDK Platform 34 / Build-Tools 34.0.0；
   - `./gradlew --no-daemon :app:assembleDebug`；
   - 把 `app/build/outputs/apk/debug/app-debug.apk` 复制为 `dist/release/ADeona-v<version>.apk`，计算 SHA-256/字节数；`dist/` 不进 git；
   - 生成/更新 `update/client.json`；
   - 用 `gh release create` 创建 `client-v<version>` 并上传 APK；若 Release 已存在，则更新标题/说明并 `gh release upload --clobber`；
   - 用 `github-actions[bot]` 提交 `update/client.json`，commit message 含 `[skip ci]`，rebase 到最新 `origin/main` 后推送 `main`。

`update/client.json` 的结构（以下尖括号/占位数字仅作示例，实际以脚本输出为准）：

```json
{
  "versionCode": 4,
  "versionName": "1.2.0",
  "apkUrl": "https://github.com/kaixuanjun/ADeona/releases/download/client-v1.2.0/ADeona-v1.2.0.apk",
  "sha256": "<64-char lowercase hex>",
  "sizeBytes": 70233100,
  "notes": "ADeona v1.2.0",
  "publishedAt": "2026-12-22T03:04:05Z"
}
```

说明：

- `apkUrl` 由 workflow 按当前 `GITHUB_REPOSITORY` 生成；在 `kaixuanjun/ADeona` 仓库中就是形如上面的地址。`sizeBytes` 是实际字节数（示例数字不是本次构建的承诺值），`publishedAt` 为 UTC ISO-8601。
- **不要在同一个 `versionCode` 下悄悄替换 APK**：workflow 在生成 manifest 前会读取已有 `update/client.json`；如果构建出的 `versionCode` 低于已发布值会失败；如果 `versionCode` 相同但 SHA-256 不同也会失败（避免已发布版本被覆盖）。每次构建内容变化都应提升 `versionCode`，`versionName` 同步更新。
- 若 GitHub 上 Release 已存在（例如上一次 workflow 在发布后、推 manifest 前失败），重新运行会用新构建覆盖同名 asset 并更新 manifest；此时仍应确保 `versionCode` 规则。
- APK 约 70 MB，**只作为 Release asset 上传，不提交进 git**。仓库公开时 Release asset 也公开可下载。
- workflow 使用仓库自动提供的 `GITHUB_TOKEN`（`permissions: contents: write`）；如果 `main` 分支保护不允许 bot 推送，需要管理员放行，或改为由维护者合入 manifest 更新。workflow 的 `[skip ci]` 用于避免 manifest 提交再次触发不必要的 CI。
- 本 workflow 假设仓库路径为 `kaixuanjun/ADeona` 的默认更新路径；如果改 owner/repo，需要同时同步 [`.github/workflows/release-client.yml`](../.github/workflows/release-client.yml)、[`scripts/release/build_and_manifest.ps1`](../scripts/release/build_and_manifest.ps1) 的默认值和 App 的 `adeonaUpdateBaseUrl`。

## 11. 端到端上线顺序（需要授权的步骤）

以下步骤需要维护者/账号持有人执行，本仓库交付不会自动完成：

1. [ ] 创建/确认 GitHub 公共仓库 `kaixuanjun/ADeona`，把当前代码（含本目录的 workflow、脚本、空 `update/config.json`）提交推到 `main`。
2. [ ] 生成并备份 `FEEDBACK_AES_KEY`；把同一把密钥配置给模型消费端；在仓库 Actions secrets 中保存 `FEEDBACK_AES_KEY`。
3. [ ] 创建仅限该仓库 `Contents: Read and write` 的 fine-grained PAT；保存为 Actions secret `FEEDBACK_REPO_TOKEN`，并准备写入 Worker secret `GITHUB_TOKEN`。
4. [ ] 准备 Cloudflare 账号和 Workers API token/account id（自动部署需要）；或在本机 `npx wrangler@4 login`。
5. [ ] 部署 Worker（Actions 的 **Deploy Feedback Worker**，或本地 `npx wrangler@4 deploy`），设置四个 Worker secrets（`GITHUB_TOKEN`、`FEEDBACK_AES_KEY`、`FEEDBACK_REPO`、`FEEDBACK_BRANCH`）。
6. [ ] 用 `/health` 和合成数据验证；确认 `feedback/inbox/...` 出现加密文件，且没有明文文本进入仓库或日志。
7. [ ] 把第 6 步得到的真实 `https://<worker>/v1/feedback` 写入 `update/config.json`，提交推送到 `main`；不要提交占位 URL。
8. [ ] 提升/确认 `app/build.gradle.kts` 的 `versionName`/`versionCode`，运行 **Release Client APK**（或本地脚本 + 手工 Release）；确认 Release asset、`update/client.json` 和 `apkUrl` 均可匿名访问。
9. [ ] 安装/更新 App，确认 App 能读取 `update/config.json` 并使用 Worker；在 App 中真实标记一条漏拦记录并上传，确认 `accepted`、加密 inbox 文件以及模型消费 workflow 的行为（模型侧阈值不足时 `exit 10` 且不移动 inbox，属于预期）。
10. [ ] 按需配置 GitHub 分支保护、Actions 权限和 secrets 轮换计划。

## 12. 故障排查

| 现象 | 可能原因 | 处理 |
| --- | --- | --- |
| `GET /health` 正常，但 POST 返回 500 `server_misconfigured` | Worker 缺少 `GITHUB_TOKEN`/`FEEDBACK_AES_KEY`，或密钥不是 32 字节 base64 | `npx wrangler@4 secret list` 看名称；重新 `secret put`；用第 4 步检查解码长度；看部署/运行日志中是否把 secrets 名拼错 |
| POST 返回 400 `invalid_source` / `invalid_label` | 文档中混入 `source != "missed_ad"` 或 `label != 1` 的行 | 仅上传标记为漏拦的文档；客户端保留待上传记录，不要手工拼接其它反馈 |
| POST 返回 400 `invalid_line_blank` / `invalid_line_json` / `invalid_line` | 文档含内部空行、坏 JSON 或非对象行 | 使用 App 生成的待上传 JSONL；空行只允许末尾换行 |
| POST 返回 400 `text_too_long` / `too_many_lines` | 单行 `text` 超过 4000 码点，或超过 2000 行 | 拆批导出；App 当前不会自动截断 text，需避免超长通知或调整上传批次 |
| POST 返回 413 `request_too_large` / `document_too_large` | body 或 JSONL 超过 2 MB | 拆批；确保原始文档不超过 2 MB |
| POST 返回 502 `github_upload_failed` | PAT 过期/无 Contents: Read and write/仓库或分支写错、分支保护、网络问题 | 重新生成最小权限 PAT；确认 `FEEDBACK_REPO`、`FEEDBACK_BRANCH` 正确且分支存在；查看 GitHub 仓库是否禁止该 token 用户写入 `main` |
| POST 返回 502 `github_conflict` | 4 次尝试都遇到 409/422 冲突（通常为并发写入同名路径；本实现每次换新 id） | 检查仓库是否有异常写入/分支保护；重试；查看 Worker 日志（日志不含正文，只有状态） |
| 发布 workflow 报无法读取 `versionName/versionCode` | `app/build.gradle.kts` 格式改变或路径不对 | 确认仍为 `versionName = "..."` 与 `versionCode = N` 行；本地运行单测/脚本检查 |
| 发布 workflow 报 `version` 输入与 Gradle 不一致 | 输入了与 `app/build.gradle.kts` 不同的版本 | 修改 `app/build.gradle.kts` 并提交，或留空输入让 workflow 自动读取 |
| APK 构建失败（SDK / 依赖下载） | Android SDK 34/Build-Tools 34.0.0 安装失败、网络或 Gradle wrapper 下载超时 | 查看 `sdkmanager` 日志；确认仓库镜像可访问；重新运行 workflow |
| `git push` 被拒绝 | 分支保护、组织策略禁止 Actions 写，或并发提交冲突 | 允许 Actions bot 推送或手工合入 `update/client.json`；在本地以 `main` 最新代码重跑 manifest 生成 |
| App 仍使用旧反馈地址/没有更新 | 已缓存 `feedbackEndpoint`；`raw.githubusercontent.com` 有缓存；`config.json` 为空或非 HTTPS；`versionCode` 未提升 | 清除 App 数据后重试；确认 `update/config.json` 已推送到 main 且是真实 HTTPS 地址；发布时提升 `versionCode` |
| App 检查不到新版本 | manifest 的 `versionCode` 不大于设备当前值，或 `apkUrl`/asset 名/tag 不匹配 | 核对 Release tag `client-v<version>`、asset 名 `ADeona-v<version>.apk`、`apkUrl` 与 `update/client.json` 三者完全一致 |
| 模型消费端无法解密/处理 inbox | 消费端未使用同一把 AES key、AAD/格式不一致、permissions 不足 | 对照第 1 节协议；确认模型 workflow 的 `contents: write` 和密钥与 Worker 一致；不要修改 inbox 后直接当成功 |

## 13. 安全、权限与风险清单

- **反馈接口没有身份认证**：`POST /v1/feedback` 是公开 HTTPS 接口，任何知道地址的人都可以提交结构合法的“漏拦”样本（Worker 只能保证字段格式和标签，不能保证内容质量）。这符合当前 Android 原生客户端无登录的设计；若滥用成为问题，可在 Cloudflare 侧加速率限制/WAF、或另加应用级 token（当前版本未实现）。不要把“有校验”误认为“有身份认证”。
- **公网仓库与 Release**：仓库和 Release asset 公开，任何人可下载 APK 并看到 encrypted inbox 文件；密钥只保存在 Worker 和 Actions secrets 中，确认 GitHub Actions 日志不打印 secrets（workflow 已避免）。
- **PAT 最小权限**：Worker 的 `GITHUB_TOKEN` 只授予 ADeona 仓库 Contents: Read and write，设置到期时间；不要使用经典全权限 PAT。Cloudflare API token 亦只授予部署所需的最小权限。
- **密钥备份**：`FEEDBACK_AES_KEY` 丢失将使已收集反馈不可读；模型侧读取需要同一密钥。发布前与 `ai-model` 负责人对齐 secret 名称、轮换和消费权限。
- **APK 签名与分发**：当前 workflow 构建的是 Debug APK（debug 签名、未混淆），适合测试/内测分发；正式商店发布前需要另行配置 release 签名和校验流程。Release tag 与版本必须唯一，避免同 `versionCode` 重复发布。
- **未执行的外部步骤**：本交付不包含 GitHub push、GitHub Release 创建、Cloudflare 登录/部署；workflow 需要真实 secrets 才能端到端运行。YAML 语法和 Worker 逻辑已在本地校验，Gradle 构建未在本次任务中执行。
