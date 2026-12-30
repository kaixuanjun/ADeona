# ADeona

端侧 AI 广告通知过滤器：在**非 root** 的 Android 手机上，用打包在 APK 内的小体积神经网络判断通知是否为广告营销，命中后立即撤销通知；正常消息、验证码、银行/政务/联系人消息直接放行。**通知分类全程在本机完成**；网络只用于检查客户端/模型更新，以及在用户主动确认后上传已标记的训练记录（漏拦 / 误拦 / 准确）。

> 目标：专注时不被营销推送和广告短信打断，同时避免关键词规则带来的误伤与绕过。

## 功能

- **端侧 AI 判断**：通知标题 + 正文送入本地 ONNX 模型（字符级 TextCNN，FP32 约 2.06 MiB）。ADeona v1.5.8 APK 已内置 **v5.4.0**（v1.5.3 及之前内置 v5.3.3）；当前在线模型为 **v5.4.7**（2026-12-30 发布，门禁全 PASS），可在应用内检查并热更新。不依赖云端、不依赖关键词规则。
- **即拦即撤**：通过 `NotificationListenerService` 读取通知，模型判为广告且概率 ≥ 阈值时调用 `cancelNotification` 撤销；正常消息完全不动。
- **安全兜底（fail-open）**：模型缺失或推理异常时不拦截、不写历史。
- **Shizuku 一键配置（非 root）**：自动授予通知使用权、敏感通知 AppOp、电池优化白名单；可选系统级撤销兜底。
- **拦截记录与反馈**：本地 SQLite 保存被拦通知，可标记「准确 / 误拦」或恢复到未标记、信任发送方；标记与原「未拦截」中标记的漏拦会一起写入同一份训练记录文档。
- **未拦截列表与统一训练记录文档**：记录页可切换到「未拦截」，查看最近 200 条由 AI 放行的通知；发现漏拦时点「标记为漏拦」。被拦截通知标记「准确」或「误拦」、未拦截通知标记「漏拦」，消息都会立即写入本机 JSONL 待导出文档（`filesDir/missed_ads_pending.jsonl`）。文档卡显示总条数与三类计数；点「导出并清空」经系统文件选择器保存后进入新一轮。详见下文。
- **监控范围与白名单**：可按应用选择监控范围，可设置应用白名单、阈值（0.50–0.95，默认 0.75）。
- **离线实验室**：输入任意文本即时查看模型判定、广告概率、耗时与模型指标。
- **常驻状态通知与断连自愈**：保护开启时由前台服务持续显示一条低优先级通知，实时标明通知监听、AI 模型与 Shizuku 的就绪状态；可在通知上直接「暂停保护」。Android 13+ 首次启动会请求通知权限。若通知被划掉，服务会在 60 秒内重发；若通知使用权仍开启但监听被系统解绑，应用会在断开回调、首页刷新、回到前台、开机/更新及前台服务每 60 秒例行检查时调用 `requestRebind` 重新连接监听，无需手动重开权限。
- **后台保活与最近任务**：默认保留最近任务卡片（Manifest 改为 `excludeFromRecents="false"`、默认也不在离开时结束任务），以便在厂商多任务界面长按/点锁将 ADeona 加入清理白名单；设置页提供按厂商定制的自启动/后台管理指引与页面入口、直接弹出系统「忽略电池优化」确认框，并保留「隐藏多任务卡片（先上锁，再开启）」开关（默认关闭；用户可在系统多任务界面先锁定 ADeona，再开启本开关让离开后收起卡片）。Android 13+ 关闭最近任务截图，避免通知内容出现在预览中。
- **一键反馈**：记录页点击「一键反馈」，弹窗明确说明只上传**已标记为漏拦、误拦或准确**的消息、未标记的不上传、绝不自动上传；上传人留空显示「匿名」，输入昵称会列入 `THANKS.md`。上传失败保留待导出文档，可重试；成功后原文档与已标记状态清空。详见下文。
- **自动更新**：检查更新源上的模型清单 `update/model.json` 与客户端清单 `update/client.json`；清单与资产按 Pages 主源 → 国内镜像 → GitHub/jsDelivr 自动回退，检查、下载、安装串行执行并复用已校验文件，避免重复更新。模型与 APK 均经 SHA-256 校验后应用（客户端安装仍需在系统弹窗确认）。启动时及常驻服务运行期间每 12 小时最多自动检查一次，设置页也可手动检查。
- **隐私**：通知分类不联网；历史与设置只保存在本机。联网仅限更新检查、下载更新，以及用户确认的一键反馈；反馈文本在离开设备前以 AES-256-GCM 加密，密钥不在 App 内。较旧版本曾不申请 `INTERNET`，v1.2.0 起按上述边界声明网络权限。

## 架构

```
NotificationListenerService.onNotificationPosted(sbn)
        │  Dispatchers.Default
        ▼
NotificationPolicy.evaluate(event, settings) ──► PASSTHROUGH（自身/常驻/组摘要/通话闹钟/白名单/未监控）
        │ CLASSIFY
        ▼
OnnxAdClassifier.classify(title + bigText/text + subText)
        │  CharTokenizer → ONNX input_ids[1,160] int64 → logits[normal, ad] → softmax
        ▼
adProbability >= settings.threshold ?
        ├─ 是 → cancelNotification(key)（+ 可选 Shizuku 兜底）→ 写 history(BLOCKED)
        └─ 否 → 放行 → 写 allowed_recent（最近 200 条）并累计扫描数
```

详细模块边界与运行时说明见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)，公共接口契约见 [docs/CONTRACTS.md](docs/CONTRACTS.md)。

### 常驻状态与后台

`GuardService` 是与通知过滤并行的前台服务：保护开启时显示「ADeona 常驻防护运行中」通知，并根据 `AppGraph.repository.dashboard` 实时刷新状态（等待通知使用权 / 等待监听连接 / AI 模型加载中 / 广告拦截已就绪；未授权 Shizuku 时追加「Shizuku 增强未开启」，不影响主拦截流程），同时显示今日已拦截条数。通知上的「暂停保护」会关闭保护开关并停止服务；首页重新开启或应用回到前台时会恢复。应用回到前台时，如果系统后台启动策略导致常驻服务启动请求被拒绝，会如实提示「常驻通知启动受限」。开机、应用更新后由 `BootReceiver` 尝试恢复，受系统后台启动策略约束。

v1.2.1 起加入两项常驻自愈：前台服务每 60 秒强制重发常驻通知（Android 14 / 部分 ROM 允许划掉前台服务通知，但服务仍在运行；此前通知仅在状态文案变化时才重发，划掉后会一直消失）；通知使用权仍开启但监听断开时，通过 `NotificationListenerService.requestRebind` 自动请求系统重新绑定。触发点包括 `onListenerDisconnected()`（立即并做 2 s/8 s/20 s 退避重试）、首页刷新/回到前台、前台服务启动及每 60 秒检查、开机/应用更新恢复。首页「等待连接」提示会说明系统重连由应用自动请求，「重新连接」按钮可再触发一次。

`MainActivity` 的 Manifest 改为 `android:excludeFromRecents="false"`，默认（`remove_from_recents_on_leave=false`）保留最近任务卡片，以便在厂商多任务界面长按/点锁 ADeona 防止一键清理同时杀掉后台进程；离开 Activity 不会 `finishAndRemoveTask()`。Android 13+ 调用 `setRecentsScreenshotEnabled(false)` 关闭最近任务截图。设置页「隐藏多任务卡片（先上锁，再开启）」可开启卡片隐藏：开启后对当前任务 `setExcludeFromRecents(true)`，并在 `onTopResumedActivityChanged(false)`、`onPause`、`onUserLeaveHint`、`onStop` 中调用 `finishAndRemoveTask()`；通知权限弹窗、Shizuku 授权弹窗、SAF 文件选择器期间通过 `ExternalFlowGuard` 保护而不结束任务，分屏时也保留界面。常驻通知和系统「正在运行的服务」仍会显示 ADeona——这是有意保留的可观测性；用户仍可在系统设置中强行停止应用，系统在极端内存压力下也可能回收进程。

Android 14+ 使用 `specialUse` 前台服务类型（`FOREGROUND_SERVICE_SPECIAL_USE` + `PROPERTY_SPECIAL_USE_FGS_SUBTYPE`）；Android 13+ 若未授予 `POST_NOTIFICATIONS`，服务仍运行，但状态栏不会显示通知。

### 为什么用 Shizuku，且它做什么

Shizuku 以 adb shell（UID 2000）身份运行，**不要求 root**。ADeona 通过 Shizuku 执行 shell 命令完成 `cmd notification allow_listener` 通知使用权授予、`dumpsys deviceidle whitelist` 电池白名单，以及 Android 15+ 上的 `appops set ... RECEIVE_SENSITIVE_NOTIFICATIONS allow`（Android 14 及以下没有该 AppOp，自动跳过，不影响监听授权）。

实际撤销由已授权的 `NotificationListenerService.cancelNotification` 完成（Android 官方能力）。调用后等待 250ms 并检查通知是否仍存在；若仍在，再用 Shizuku 执行 `cmd notification cancel <id> <package>` 作为兜底。Android 14 模拟器实测该子命令不存在，此时会在拦截记录的原因中标注「撤销失败」，不影响主路径。

> 不同厂商 ROM 可能限制后台监听或通知撤销；遇到时请在系统设置中允许自启动/后台运行，并关闭对 ADeona 的电池优化。

### 未拦截列表与统一训练记录文档

记录页在标题下方先显示「训练记录文档」卡片，再往下是「已拦截 N / 未拦截 N」双列表切换；文档同时包含两个列表的已标记样本，因此放在切换按钮上方。「未拦截」展示被 AI 判断为正常而放行的通知（最多最近 200 条；被白名单、信任发送方、通话/闹钟等结构规则直接放行的通知不会记录）。「已拦截」列表保留筛选、反馈与信任发送方功能。

「训练记录文档」统一保存用户**显式标记**的三类样本，未标记的记录不进入文档、不会上传：

| 类别 | 操作位置 | `source` | `label` | 含义 |
|---|---|---|---|---|
| 漏拦 | 未拦截 → 标记为漏拦 | `missed_ad` | 1 | 本应拦截的广告被模型放行 |
| 准确 | 已拦截 → 准确 | `feedback` | 1 | 用户确认这条确实是广告、拦截正确 |
| 误拦 | 已拦截 → 误拦 | `feedback` | 0 | 正常消息被模型误拦截 |

1. 点击标记后，应用立即以原子写更新本机待导出文档 `filesDir/missed_ads_pending.jsonl`；已标记的卡片还提供「恢复到未标记」，点击后立即从文档移除。切换「准确 / 误拦」会原地替换同一样本，不产生重复行。去重键是 `(source, notification_id)`：漏拦使用未拦截列表的记录 id，反馈使用已拦截历史记录 id，两者编号可能相同但互不影响。
2. 文档卡显示「待导出 N 条 · 漏拦 a / 误拦 b / 准确 c」。点「导出并清空」经系统文件选择器（SAF，`CreateDocument("application/octet-stream")`，避免保存时被追加 `.txt`）选择保存位置，建议文件名为 `adeona_missed_yyyyMMdd_HHmmss.jsonl`。
3. 导出成功后进入新一轮：待导出文档、两组已标记状态，以及数据库中所有 `CORRECT` / `FALSE_POSITIVE` 反馈标签都会重置；拦截/未拦截历史与统计保留。失败或取消保存时，文档与标记均保留、不丢数据。
4. 升级前在旧版本中已标记但尚未进入文档的「准确 / 误拦」记录，会在应用启动时自动补入统一文档（不重复、不覆盖已有行）。

每行是一条 JSONL，字段与反馈导出风格一致：

```json
{"text":"标题 正文","label":1,"source":"missed_ad","app":"应用名","package":"com.example.app","score":0.42,"timestamp":1790000000000,"model_version":"5.0.0","notification_id":7}
{"text":"标题 正文","label":1,"source":"feedback","app":"应用名","package":"com.example.app","score":0.93,"timestamp":1790000000001,"model_version":"5.0.0","notification_id":3}
{"text":"标题 正文","label":0,"source":"feedback","app":"应用名","package":"com.example.app","score":0.88,"timestamp":1790000000002,"model_version":"5.0.0","notification_id":2}
```

`text` 是通知标题与正文（空白合并）；`score` 是当时模型的广告概率；`timestamp` 为该通知记录时间；`model_version` 是当时生效的模型版本。该文档不上传，导出位置和后续用途完全由用户决定。

> 说明：数据库升级到 v2 时只增量创建 `allowed_recent` 表，不删除 v1 的拦截/统计表。v1.5.0 起记录页不再提供「清空已拦截记录」按钮；反馈与训练记录统一通过「训练记录文档」卡片导出、上传与清空。

### 一键反馈与隐私

1. 只有在「训练记录文档」中已有标记（待导出条数 > 0）时，「一键反馈」按钮才可点击。
2. 点击后弹出确认框，说明只会请用户确认并上传**已标记为漏拦、误拦或准确**的样本；未标记的通知不会上传；软件不会自动上传。上传人输入框留空时显示「匿名」，填写昵称则随样本附带昵称并可能出现在仓库 `THANKS.md`。
3. 点击「同意并上传」后，App 把 `missed_ads_pending.jsonl` 作为文档提交到反馈地址（默认 `https://adeona-feedback.pages.dev/v1/feedback`，可由 `update/config.json` 的 `feedbackEndpoint` 覆盖）。Cloudflare Pages Functions 先校验三类行，再用 AES-256-GCM 加密成信封、以 `inbox:<id>` 写入 Workers KV；服务端与仓库里只有密文信封，解密密钥只存在于部署 secret 与 GitHub Actions secret 中。仓库不保存反馈明文。
4. 上传成功后 App 调用与「导出并清空」相同的清空流程，弹窗自动关闭，待导出文档与已标记状态清空，历史记录保留；失败（网络、服务端、未配置）时弹窗显示中文错误，**文档保留**，可稍后重试。
5. 若上传服务尚未部署（`feedbackEndpoint` 为空），弹窗会提示“反馈服务尚未配置”，文档不会丢失。

> 一键反馈是可选功能；用户也可继续用「导出并清空」把 JSONL 保存到本地后手动导入。端侧通知判断不依赖该服务。

### 自动更新

- 模型清单 `update/model.json` 列出 `version` 与三个资产（`ad_classifier.onnx`、`vocab.json`、`model_meta.json`）的下载 URL、SHA-256、大小；客户端清单 `update/client.json` 列出 `versionName`、`versionCode`、下载 URL、SHA-256、大小和更新日志。
- App 在启动时和常驻服务运行期间每 12 小时最多自动检查一次（`UpdateLimits.AUTO_CHECK_INTERVAL_MS`，prefs 记录 `lastAutoCheckAt`）；也可在设置页「自动更新」卡手动检查。
- 模型更新：下载到 `filesDir/ai/`，严格校验 SHA-256/大小/文件清单后让 `OnnxAdClassifier` 热重载；失败回滚到随 APK 打包的内置模型，旧模型继续可用。
- 客户端更新：仅在用户确认下载后把 APK 校验并保存到 `filesDir/updates/`，再通过 `FileProvider` 交给系统安装器；Android 要求用户允许「安装未知应用」并在系统界面确认安装。Debug 构建版本升级到同包名新版本即可覆盖安装。
- 更新清单默认通过 `https://adeona-feedback.pages.dev/update/` 分发（v1.3.1 起）：Cloudflare Pages Worker 从仓库 `main` 分支读取 `update/{config,model,client}.json`，返回 `Cache-Control: no-store`。v1.5.0 起清单中的 `mirrors` 数组提供 `gh-proxy.com`、`ghproxy.net` 与 GitHub 直链镜像，清单与资产在所有线路间自动回退；模型与 APK 资产由 Pages 白名单代理 `/update/assets/<tag>/<file>` 从 GitHub Release 流式转发（仅允许模型三件套与 `ADeona-v<版本>.apk`，非法路径 404）。`update/config.json` 下发反馈地址，反馈地址另有内置兜底 `https://adeona-feedback.pages.dev/v1/feedback`。配置与密钥约定见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

### 用导出的训练记录文档继续训练

1. 按上一节「导出并清空」得到统一训练记录文档（三类都在这一个 JSONL 里：漏拦 `missed_ad` / label 1、准确 `feedback` / label 1、误拦 `feedback` / label 0）。v1.5.0 起原设置页「导出反馈数据」已移除，导出入口统一在记录页「训练记录文档」卡片，一份文档包含三类样本。把导出文件从手机下载或拷贝到电脑。
2. 导入并清洗（按每行的 `source` / `label` 区分三类；会自动校验 schema、去重、处理冲突标签，并与验证/测试/手写/锁定/公开留出集做 exact + 4-gram Jaccard 隔离）：

```powershell
ml\.venv\Scripts\python.exe ml\import_user_docs.py `
  --feedback "C:\path\to\adeona_missed_20261222_120000.jsonl" `
  --out-dir ml\user_data
```

单独的漏拦/反馈文件也可分别用 `--missed` / `--feedback` 传入，两个参数都可重复。若同一个通知（相同文本）出现矛盾标签（例如既标为漏拦又标为准确），导入会把它隔离，不会同时作为正负样本训练。

3. 看 `ml\user_data\import_report.json`：`valid` 为通过校验的行数，`imported` 为最终可训练行数，`bySource` / `byLabel` / `byClass` 给出三类样本计数，`quarantined` 会写出 `quarantine.jsonl` 和原因（schema 错误、标签冲突、重复、与保留测试集近似等）。原文件不会被改动。
4. 合并训练、导出并复评。下面沿用发布模型结构（embedding 128 / channels 160 / kernels 2-3-4-5），训练命令的 `--extra-train` 指向导入结果；模型卡中的复现命令给出当前默认参数：

```powershell
cd ml
.\.venv\Scripts\python.exe train.py --data-dir data_v5_nodebias --out-dir artifacts\v5_user_next `
  --extra-train user_data\imported.jsonl --epochs 10 --threads 8 --patience 4 `
  --label-smoothing 0.05 --token-dropout 0.25 --embed-dim 128 --channels 160 --dropout 0.35
.\.venv\Scripts\python.exe export_onnx.py --checkpoint artifacts\v5_user_next\best_model.pt `
  --vocab artifacts\v5_user_next\vocab.json --out-dir artifacts\v5_user_next `
  --assets-dir ..\app\src\main\assets\ai --asset-format fp32
```

5. 训练/导出/评测脚本与新模型资产必须重新通过独立 QA（`scripts\qa\verify_v5.py`、`scripts\qa\verify_model.py --apk`）后才适合发布。用户样本数量少时不要把全部样本当作验证集；保留独立的手写/锁定/公开留出集用于比较。

## 目录结构

```
app/                        Android 应用（Kotlin + Jetpack Compose + Material 3）
  src/main/java/com/adeona/app/
    core/                   模型推理、分词、策略、仓库、Shizuku 管理
    service/                NotificationListenerService + 常驻前台服务/状态通知/暂停与开机接收器
    ui/                     Compose 界面（首页 / 记录 / 实验室 / 设置）
  src/main/assets/ai/       打包的模型资产：ad_classifier.onnx、vocab.json、model_meta.json
ml/                         数据生成、训练、ONNX 导出与评估脚本，反馈消费/重训/发布流水线（见 docs/DATASET.md、docs/MODEL_CARD.md）
server/feedback-worker/     Cloudflare Pages Functions：接收一键反馈、AES-256-GCM 加密后写入 Workers KV
update/                     自动更新清单：model.json（模型）、client.json（客户端，发布后生成）、config.json（反馈服务地址）
.github/workflows/          retrain-model.yml（每周消费反馈并重训/门禁/发布模型）、release-client.yml（固定 release keystore 构建并发布客户端）
scripts/build.ps1           一键构建 Debug APK（PowerShell 7）
scripts/qa/                 独立 QA：模型复算、单元测试、模拟器冒烟
docs/                       架构、契约、模型卡、数据集说明、QA 报告、部署与运维说明
THANKS.md                   上传人昵称致谢（公开）
```

## 构建

前置：

- JDK 21（Android Gradle Plugin 8.5.2 要求 JDK 17+）
- Android SDK：Platform 34、Build-Tools 34.0.0、Platform-Tools
- 首次构建需要能访问 Gradle/Maven 仓库；仓库镜像已在根 `build.gradle.kts` / `settings.gradle.kts` 配置

```powershell
# 1) 配置 SDK 路径（若不存在 local.properties）
"sdk.dir=C\:\\Android\\Sdk" | Set-Content local.properties

# 2) 构建 Debug APK
.\scripts\build.ps1
# 或： .\gradlew.bat --no-daemon assembleDebug

# 3) 产物
app\build\outputs\apk\debug\app-debug.apk
```

Windows 下若 `gradlew.bat` 首次下载 Gradle 失败，可设置 `networkTimeout=60000`（已在 `gradle/wrapper/gradle-wrapper.properties` 中设置），或使用本地 Gradle 8.7。

## 安装与首次配置

1. 安装 APK：`adb install -r app\build\outputs\apk\debug\app-debug.apk`
2. 首次启动允许通知权限（Android 13+）：授权后状态栏会显示常驻防护通知；拒绝时服务仍运行，但状态栏看不到通知，可在系统应用通知设置中重新开启。
3. 安装并启动 [Shizuku](https://shizuku.rikka.app/)（Android 11+ 可通过无线调试启动；旧系统可借助 ADB）。
3. 打开 ADeona → 首页 →「运行条件」：
   - 在 Shizuku 中授予 ADeona 权限；
   - 点击「一键修复」：自动开启通知使用权、敏感通知 AppOp、加入电池优化白名单；
   - 若部分 ROM 不支持自动开启通知使用权，按页面提示到系统「通知使用权」中手动打开 ADeona。
4. 保持「保护中」开关打开。之后在「实验室」可离线测试任意文本；在「记录」可查看拦截结果并反馈误拦。

## 测试与验收

```powershell
# 单元测试（分词 / 策略 / 判定 / 反馈导出 / Shizuku 命令构造）
.\gradlew.bat --no-daemon testDebugUnitTest

# 模型资产独立复算（不依赖生产代码，含指标/泄漏/边界用例）
ml\.venv\Scripts\python.exe scripts\qa\verify_model.py
# 追加 --apk app\build\outputs\apk\debug\app-debug.apk 可同时核对 APK 内打包的三项资产
# v5 完整门禁复核（阈值从 model_meta 读取；6 组数据集 + 泄漏 + APK 资产）
scripts\qa\.venv\Scripts\python.exe scripts\qa\verify_v5.py --candidate ml\artifacts\v5_candidate_final --apk app\build\outputs\apk\debug\app-debug.apk

# 模拟器端到端冒烟（安装 APK、授权 listener、post 通知、检查 SQLite/logcat/截图）
.\scripts\qa\smoke_emulator.ps1
```

**最终验收（ADeona v1.5.8 / 内置模型 v5.4.0 @ 0.75；GitHub Release `client-v1.5.8` 资产 `ADeona-v1.5.8.apk` 63,864,893 B、SHA-256 `d3d64c24beb250b73217ec9898077ed4f93e13eced7fa4d9b105724403b0a42c`；`release-client.yml` run `51888520718`（run_number 16），Pages `update/client.json` 返回 versionCode 17 / 1.5.8，清单提交 `0a1ccff`）**：v1.5.8 仅调整设置页后台保活卡片文案，不改隐藏逻辑：开关标题改为「隐藏多任务卡片（先上锁，再开启）」，默认关闭时副标题为「状态栏可见 · 保留最近任务卡片（可锁定防清理）」；开启后副标题变为「状态栏可见 · 多任务卡片已隐藏」，说明提示先关闭开关、在系统多任务界面锁定后再开启，离开应用即隐藏卡片而防护继续运行。实测（API 34 AVD，debug 与发布版 1.5.8，`versionCode=17`）：Gradle 单测/assembleDebug 通过；设置页文案与开关状态正确，开启后按 HOME 的 `dumpsys activity recents` 不含 ADeona 任务，`GuardService isForeground=true foregroundId=1001` 与 `AdGuardListenerService` 仍在运行；发布 APK 与清单大小/SHA-256 一致，`aapt2`/`apksigner` 核对 versionCode 17 与固定 release 签名证书。限制：与 v1.5.7 相同，厂商一键清理/强行停止策略仍由系统控制，需在厂商后台设置中允许自启动、将电池设为无限制并在最近任务中先锁定；锁卡后若再次开启隐藏，需按提示先关闭开关才能重新锁定。详见 [docs/QA_REPORT.md](docs/QA_REPORT.md) §27。证据 `scripts/qa/artifacts/model_web_20261226/`。

**最终验收（ADeona v1.5.7 / 内置模型 v5.4.0 @ 0.75；GitHub Release `client-v1.5.7` 资产 `ADeona-v1.5.7.apk` 63,864,893 B、SHA-256 `f580f9559d4e2fc26a6f15933bbded48c19e1e971b3c09f8303bfae18ccde53a`；`release-client.yml` run `51884534435`（run_number 15），Pages `update/client.json` 返回 versionCode 16 / 1.5.7，清单提交 `3fafaaa`）**：v1.5.7 针对“点击一次手机清理内存，软件就被杀掉”把默认行为从“尽快隐藏最近任务”改为“保留最近任务卡片”：① `MainActivity` 的 Manifest `excludeFromRecents` 改为 false，默认不再 `finishAndRemoveTask()`；设置 `remove_from_recents_on_leave` 默认 false，仅用户开启设置页「离开后自动移出最近任务（旧行为）」后才在离开时移除任务；Android 13+ 关闭最近任务截图。② 新增 `OemBackgroundSettings` 按厂商（小米/红米、华为、荣耀、OPPO/一加/realme、vivo/iQOO、魅族、三星、传音，其他回退系统电池优化/应用详情）打开自启动/后台管理页并显示指引；首页新增「清理内存后被杀？打开后台保活设置」按钮；设置页 Guard 卡片新增「打开后台保活设置」与「忽略电池优化」按钮。③ 新增 `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` 权限，`requestIgnoreBatteryOptimization()` 直接拉起系统 `ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` 确认框（失败回退到电池优化列表），无需 Shizuku。④ 新增 `OemBackgroundSettingsTest` 4 个单元测试。实测（API 34 AVD，debug 1.5.6/1.5.7，`versionCode=16`、1001 前台正常）：首页按钮可打开 AOSP `Settings$HighPowerApplicationsActivity`；设置卡片/开关/厂商指引正常；「忽略电池优化」直接弹系统 `RequestIgnoreBatteryOptimizations` 确认框，点 ALLOW 后 `dumpsys deviceidle whitelist` 含 `user,com.adeona.app,10164`、首页显示“已白名单”；默认按 HOME 后 `dumpsys activity recents` 仍保留 ADeona 任务卡片，打开旧行为开关后只保留单实例任务按 HOME 不再出现在最近任务；Gradle 单测/assembleDebug 通过。发布版 OTA（1.5.6 release → API 34 AVD）：应用自动检查并下载 1.5.7（60.9 MB，SHA-256 `f580f955…de53a` 与清单一致），PackageInstaller 更新后 `versionCode=16` / `1.5.7`、1001 前台、监听已连接、最近任务保留卡片，首页显示「清理内存后被杀？打开后台保活设置」。限制：该改动解决“默认自行移除最近任务卡片、无法在厂商多任务界面锁定”的应用侧问题，无法绕过厂商 ROM 的一键清理/强行停止策略；物理机需在厂商设置中允许自启动、后台无限制并在最近任务锁定 ADeona；仅在 AOSP API 34 AVD 验证，厂商页面跳转与一键清理效果未逐机型实测。详见 [docs/QA_REPORT.md](docs/QA_REPORT.md) §26。证据 `scripts/qa/artifacts/model_web_20261226/`。

**最终验收（ADeona v1.5.6 / 内置模型 v5.4.0 @ 0.75；GitHub Release `client-v1.5.6` 资产 `ADeona-v1.5.6.apk` 63,864,577 B、SHA-256 `ca2ab74bab66e02a7f0c74793d0b4ecaa04bba8084a96944c50f3f4fb450bc9b`；`release-client.yml` run `51793596210`，Pages `update/client.json` 返回 versionCode 15 / 1.5.6）**：v1.5.6 针对“通知使用权仍然会掉”新增不依赖 Shizuku 在线的直修通道与连接态校验：① `NotificationAccessWriter`（需 `WRITE_SECURE_SETTINGS`）在监听安全设置被清空时写回本应用监听组件；Shizuku 授权期间心跳会自动执行 `pm grant` 预授予该权限（10 分钟节流），之后 Shizuku 离线也可直修；只有 `ListenerConnection.isConnected()` 确认真正重连才算成功（写入后 `requestRebind(force=true)` 并最多等待 2.5 秒，超时返回“系统未重新连接监听服务”而不误报）。② `needsRepair`、权限提醒与首页状态同时检查监听实际连接状态，不再只看 `enabled_notification_listeners` 字符串；Shizuku 离线且监听被系统显式禁用（`cmd notification disallow_listener`，写回设置无法解除）时，保留 1001 常驻通知并每 10 分钟发 1002 高优先级恢复提醒，监听恢复后自动撤下；首页未连接时按钮改为“去系统设置”。③ Shizuku 在线时自动执行 `allow_listener` 恢复显式禁用并重绑，成功后才记录“通知使用权已授予”。API 34 AVD 调试包及 1.5.5 release → 1.5.6 真机 OTA 实测：升级后 `versionCode=15` / `1.5.6`、1001 通知与看门狗闹钟保持；Shizuku（UID 2000）授权后 60 秒内日志 `已提前授予常驻直修权限 WRITE_SECURE_SETTINGS`、`WRITE_SECURE_SETTINGS: granted=true`；Shizuku 离线时清空 `enabled_notification_listeners`，约 60 秒心跳写回并显示“通知使用权已生效”；Shizuku 离线时 `disallow_listener` 后心跳给出 1002（channel `adeona_permission_alert`，importance 4）且 1001 保持，`allow_listener` 后 1002 自动消失；Shizuku 在线时 `disallow_listener` 由心跳执行 `allow_listener` 恢复；logcat 无 FATAL。限制：`WRITE_SECURE_SETTINGS` 需先经 Shizuku 授权或 adb 授予一次；系统显式 disallow 只能由 Shizuku 在线 `allow_listener` 或用户在系统设置重新开关解除，否则应用每 10 分钟重发 1002。详见 [docs/QA_REPORT.md](docs/QA_REPORT.md) §25。证据 `scripts/qa/artifacts/adeona_v156_qa/`（含 Release APK、在线清单 `client_online_156.json`、升级/权限/提醒/自愈日志与 UI dump）。

**最终验收（ADeona v1.5.5 / 内置模型 v5.4.0 @ 0.75；GitHub Release `client-v1.5.5` 资产 `ADeona-v1.5.5.apk` 63,864,541 B、SHA-256 `bc74449dea10d20b47337893c69944a98b875ad520ec67afaadd46fc7dbf8e7c`；`release-client.yml` run `51698219406`，Pages `update/client.json` 已返回 versionCode 14 / 1.5.5）**：v1.5.5 针对“通知使用权仍然会掉、常驻通知消失”增加进程外看门狗与降级保活：① `GuardWatchdog` 用 `AlarmManager.setAndAllowWhileIdle`（`ELAPSED_REALTIME_WAKEUP`，约 15 分钟后一次性唤醒，触发后由接收器重新预约）注册 `com.adeona.app.action.GUARD_WATCHDOG`，`GuardWatchdogReceiver` 收到后重新调度并直接 `startForegroundService(GuardService)`，同时触发常驻通知/监听检查；`GuardService` 启动/`onTaskRemoved`/`BootReceiver` 均会预约看门狗，用户关闭保护或 `GuardService.stop()` 时取消。② 60 秒心跳发现主通知渠道 `adeona_guard` 被用户关闭时切换到 `adeona_guard_fallback` 重发 1001（主渠道恢复后切回）；常驻通知被划掉后下一轮心跳重发。`AdGuardListenerService.onListenerDisconnected` 也预约看门狗并尝试权限自愈/重绑。③ 监听使用权或通知权限缺失且当前无法直接恢复（例如 Shizuku 未运行）时，每 10 分钟发一条高优先级恢复提醒通知（`adeona_permission_alert`，id 1002，点击打开应用修复），权限恢复后自动撤下；监听使用权缺失场景下 1001 常驻通知仍保持显示；若 POST_NOTIFICATIONS/通知总开关关闭导致 1001/1002 被系统屏蔽，授权恢复后自动重发 1001。API 34 AVD 调试包实测：主渠道关闭后 72 秒内 1001 切到备用渠道（importance 2）；划掉 1001 后 60 秒内重发且 `isForeground=true`；`am stopservice` 后通过看门狗广播在后台重建服务并恢复 1001；撤销监听使用权后下一轮心跳发出 1002 提醒、恢复监听后 1002 自动消失；查询到看门狗闹钟已注册，logcat 无 FATAL。证据 `scripts/qa/artifacts/adeona_v155_qa/`。发布版 OTA 复测（1.5.4 release → 系统 PackageInstaller → 1.5.5）：应用从 Pages 检查并下载 1.5.5（Release 资产 63,864,541 B、SHA-256 `bc74449d…8e7c` 与清单一致），升级后 `versionCode=14` / `1.5.5`，1001 通知仍在；`dumpsys alarm` 出现 `tag=*walarm*:com.adeona.app.action.GUARD_WATCHDOG`（`ELAPSED_REALTIME_WAKEUP`，触发窗口约 +11 分钟），`GuardService isForeground=true foregroundId=1001`；在桌面后台用 root adb 停服务后发送看门狗广播，服务与 1001 恢复（监听仍启用、监听已被撤销两种状态均允许后台启动 FGS）；撤销监听 70 秒内出现 1002（importance 4）且 1001 保持，恢复监听后 1002 自动消失；划掉 1001 后 68 秒内重发；logcat 无 FATAL。限制：Shizuku 未运行或被系统限制后台拉起授权界面时，ADeona 只能保持常驻通知并发出恢复提醒，仍需用户点开应用/系统授权；系统“强行停止”会清除 AlarmManager 并阻止接收器，直到用户再次打开；部分厂商省电策略可能推迟闹钟。详见 [docs/QA_REPORT.md](docs/QA_REPORT.md) §24。

**最终验收（ADeona v1.5.4 / 内置模型 v5.4.0 @ 0.75；GitHub Release 资产 `ADeona-v1.5.4.apk` 63,864,513 B、SHA-256 `315f40ee2496f83c8240a7b282faa4c8dabcdb70ecfd7aaff86270e0b9263156`；`release-client.yml` run `51528681917`）**：v1.5.4 修复客户端升级后通知使用权丢失（系统换包会回收 `moe.shizuku.manager.permission.API_V23`，导致 Shizuku 自愈被卡住）：`ShizukuManager.requestPermissionIfNeeded()` 在授权缺失且 binder 可用时自动拉起 Shizuku 授权弹窗（同进程 15 分钟节流），用户点「Allow all the time」后下一轮心跳恢复通知监听与电池白名单；内置模型升级到 v5.4.0。实测（API 34 AVD，1.5.3 release → 系统 PackageInstaller 真实 OTA → 1.5.4）：安装后未打开应用即自动弹出 “Allow ADeona to access Shizuku?”；logcat `06:52:43.010 ShizukuManager: Shizuku 授权缺失，已自动发起授权请求 (force=false)` → `ActivityTaskManager START ... RequestPermissionActivity ... result code=0`；允许后 `06:53:43.200 NotifSelfHeal: 权限自愈: 电池白名单=已加入`，首页显示 Shizuku 已获得授权、通知使用权已生效；随后撤销监听（`cmd notification disallow_listener`）在 60 秒内由 `06:54:43.275 NotifSelfHeal: 权限自愈: 通知使用权=已授予` 自动恢复。Gradle `:app:testDebugUnitTest :app:assembleDebug` 通过（`BUILD SUCCESSFUL in 39s`）；本地 debug 首装同样自动弹出 Shizuku 授权并恢复权限。证据 `scripts/qa/artifacts/adeona_v154_qa/`。限制：系统授权弹窗仍需用户点一次允许；拒绝后 15 分钟内不重复弹窗；若系统禁止后台拉起授权界面，则下次启动/打开应用时自动重试。

**最终验收（ADeona v1.4.0 / 模型 v5.2.0 @ 0.75；本地 release APK 63,864,597 B、sha256 `a06c2955ab8bf32f5e0e76c52def68c2a213cf8b02c804d4717ce60ea966afa7`；GitHub Release 资产 63,864,597 B、sha256 `65738daad9a0a57763c6aad44462ac5c7a0fc42bf360a67eed71b8d2461b8934`）**：v1.4.0 将模型升级到 v5.2.0，并新增 Shizuku 权限定时自愈：保护开启且 Shizuku 已授权时，GuardService 启动立即检查并每 60 秒检查通知运行时权限、通知总开关、通知使用权与电池白名单，按需恢复并重发常驻通知。独立 QA（API 34 AVD，全新安装 release）**23 PASS / 0 FAIL / 1 WARN / 2 UNVERIFIED**：模型目标句“刘金宗—九想：卧槽牛逼”p(ad)=0.018280（v5.1.0 为 0.858567），7 个变体 + dpsk 正常消息全部放行，3 条 100 元券/得物广告仍拦截；实机 8 条通知 5 条保留/3 条撤下，DB 与页面统计一致；仅撤销通知监听的两次自愈分别 24.05s、57.05s（组合撤销通知权限+监听时进程被系统重启，2.75s 内启动首轮自愈）；一键修复、权限弹窗与终态 FGS id 1001 正常；7 份 logcat 无 FATAL/ANR/OrtException。详见 [docs/QA_REPORT.md](docs/QA_REPORT.md) §22，证据 `scripts/qa/artifacts/adeona_v14_qa/`。WARN：首页 Shizuku 副文案显示 `UID —`（功能不受影响）。UNVERIFIED：API 34 AVD 无法有效制造通知总开关关闭分支；Shizuku 未授权/未运行时的失败路径。模型 locked600 门禁仍未通过，见“模型与已知验收问题”。

**v1.3.1 历史验收（ADeona v1.3.1 / 模型 v5.1.0 @ 0.75；本地 release APK 63,848,429 B、sha256 `f6547e00d8e98cb70d529de6e6c9904a328844101d5e1701047621bf7554d45a`；GitHub Release 资产 63,848,429 B、sha256 `eb7679e2fb3541ca15e12dc9a9d46400c0dd4ae615ff79004786a15da32fd804`）**：v1.3.1 仅将更新清单基址切到无缓存 Pages 代理并递增版本，模型与业务代码沿用 v1.3.0。独立 QA（API 34 AVD，全新安装）结论 **27 PASS / 0 FAIL / 2 WARN / 3 UNVERIFIED**：本地 release f654… 签名证书 `24a4…9fa7f`、versionCode 7 / 1.3.1、模型资产 onnx c5d6…/vocab 193b…/meta 41e7… 与 APK 内置一致；设置页客户端显示“已是最新 1.3.1”、模型“已是最新 5.1.0”，Pages `config/model/client` 均为 `no-store`，APK 内为 Pages 更新源（同时 gcore/fastly 仍返回 1.2.0，对照证明走 Pages）；常驻前台服务（id 1001）与监听正常，6 条通知 3 保留（含“我去牛逼”“你是独立使用dpsk做的吗”）/3 拦截；漏拦、误拦、准确三类写入文档后触发匿名反馈，KV 仅新增 1 个信封、解密 3 行 source/label 匹配，仅 ack 该测试信封后导出归零。详见 [docs/QA_REPORT.md](docs/QA_REPORT.md) §21，证据 `scripts/qa/artifacts/adeona_v13_qa/v131_final/`。WARN：发布后 Pages/上游清单约 2–3 分钟延迟（最终正确刷新）；首页“已反馈 0 条”在上传清空标签后归零的口径歧义。UNVERIFIED：CI 产物 eb76… 未在模拟器安装（以本地 f654… 验收）、高版本触发的客户端 APK 下载/安装、真实 Shizuku。v1.3.0 的三类记录/导出/反馈完整验收见 §20（26 PASS / 0 FAIL / 2 WARN / 2 UNVERIFIED，本地 APK `72362419…`）；v5.1.0 自动门禁 locked600 仍未通过，见上方“模型与已知验收问题”。

**v1.2.1 历史验收（ADeona v1.2.1 / 模型 v5.0.0 @ 0.75；本地 release APK 63,848,033 B、sha256 `A27514CEDA53334526CF2BE39E45A293D3069BE51DE3D5279CBA2BA7C906563D`；GitHub Release 资产 63,848,033 B、sha256 `81ec450dfc81ebe2de5ff29439dd03db463f511a19f0aaa9a6239dc62c10064e`）**：`release-client.yml` 运行 `51004581353` 成功，发布 `client-v1.2.1 / ADeona-v1.2.1.apk` 并自动提交 `update/client.json`（versionCode 5 / 1.2.1）。固定 release 签名（v2 校验通过，证书 sha256 `24a492b3fba3e917a3768bf2f65b1ef9bc747a6457295cb02567345a25e9fa7f`），versionCode 5 / versionName 1.2.1，非 debuggable；JVM 单测 **14 个测试类 / 110 tests / 0 failure / 0 error / 0 skipped**。本次修复用户反馈的“使用一段时间后常驻通知消失、监听未连接”：`GuardService` 每 60 秒重发常驻通知，并在监听断开/刷新/回到前台/服务启动/开机等路径调用 `NotificationListenerService.requestRebind` 自动重连。API 34 AVD 全新安装 release 后实测：监听“已连接”、`GuardService isForeground=true foregroundId=1001 types=40000000`、常驻通知 `ADeona 常驻防护运行中` 可见；从通知栏划掉后约 60 秒通知重新出现，前台服务持续运行且监听仍连接（证据 `scripts/qa/artifacts/rel121_home.xml`、`rel121_notif_before.xml`、`rel121_notif_after_swipe.xml`、`rel121_notif_repost.xml`）。`requestRebind` 确已向系统发出并有 logcat 证据，但 API 34 AVD 上未能稳定制造“通知使用权仍开启、监听被系统解绑”的长时断连状态，因此自动重连的断连复现仍属未完全验证；常驻通知划掉后恢复已实测。详见 [docs/QA_REPORT.md](docs/QA_REPORT.md) §19。

**v1.2.0 历史验收（ADeona v1.2.0 / 模型 v5.0.0 @ 0.75；release APK 63,848,033 B；sha256 `25dc4f688e5ab316ff9c961717e6a2ce717449e3573275363abe24291815b12f`）**：固定 release 签名（v2 校验通过，证书 sha256 `24a492b3fba3e917a3768bf2f65b1ef9bc747a6457295cb02567345a25e9fa7f`），versionCode 4 / versionName 1.2.0，非 debuggable；JVM 单测 10 个测试类 / **110 tests / 0 failure / 0 error / 0 skipped**。模拟器（API 34）全新安装 release 后验证：启动与通知权限、通知监听授权、常驻前台服务（GuardService，id 1001，types 40000000）、正常通知保留（p=0.025499）、广告拦截（p=0.956222）、首页统计 1/2、未拦截列表与漏拦标记（pending 223 B / 1 行）、一键反馈弹窗匿名文案、上传后 pending 清空且未拦截记录保留、模型检查（gcore 上 `model.json` 返回 v5.0.0 且哈希一致）。一键反馈的真实服务端链路另由 lead 用 debug 16BA 实机验证：上传后 Cloudflare KV inbox 收到加密信封，导出、AES-256-GCM 解密内容正确（label=1、source=missed_ad、clientVersion=1.2.0、modelVersion=5.0.0、uploader=匿名），ack 后条目删除；证据 `scripts/qa/artifacts/live_feedback_uploaded.png`。release 的单次上传也成功清空 pending。2026-12-22 手动触发 `retrain-model.yml`（run 50974786184）验证了后端到训练的链路：成功从 KV 导出拉取 **3 个加密信封**，`consume_feedback.py` 校验后可用 **2 条 < 20**，按设计跳过重训并保留 inbox（未 ack）；尚无通过门禁的新模型发布。

**模型与已知验收问题**：v5.2.0（候选 A）的自动发布门禁仍是 **FAIL**：locked600 召回 .7704（<.85）、AUC .9727（<.99），FPR .0198、另几组集与资产检查通过，自动流水线不会发布该模型；v1.4.0 由 lead 手动发布 A，保留全部真实指标与权衡。v5.1.0（候选 E）历史门禁同样 FAIL（locked600 R .7857/AUC .9711），曾在 v1.3.0 手动发布并沿用至 v1.3.1。**QA-A01 自 v1.5.7 起默认不再是缺陷**：应用默认保留最近任务卡片供用户在多任务界面锁定；v1.5.8 起设置开关改名为「隐藏多任务卡片（先上锁，再开启）」（默认关闭），开启后离开应用即收起卡片，用户可先锁定再开启。旧行为下 API 34 AVD 直接按最近任务时仍可能间歇看到残留卡片（Home 路径正常）。**QA-A02 已修复**：上传清空 pending 后弹窗自动关闭。**未覆盖**：客户端更新真实下载与系统安装；API 34 AVD 通知总开关关闭与 Shizuku 失败路径（v1.4.0 QA §22）。

验收记录、真实指标与模拟器证据见 [docs/QA_REPORT.md](docs/QA_REPORT.md) §16–§27；v1.5.8/v1.5.7 证据在 `scripts/qa/artifacts/model_web_20261226/`；v1.5.6 证据在 `scripts/qa/artifacts/adeona_v156_qa/`；v1.4.0 证据在 `scripts/qa/artifacts/adeona_v14_qa/`，v1.3.0 证据在 `scripts/qa/artifacts/adeona_v13_qa/final51/`，v1.3.1 验收在 `scripts/qa/artifacts/adeona_v13_qa/v131_final/`；v5 模型证据在 `scripts/qa/artifacts/v5_final/` 与 `scripts/qa/artifacts/emulator_e2e_v5_final_r2/`。可直接安装的 APK 归档在 `dist/`（`ADeona-v1.4.0.apk`、`ADeona-v1.3.1.apk`、`ADeona-v1.3.0.apk` 及历史版本；`dist/SHA256SUMS.txt` 同步更新，哈希与 GitHub Release 资产一致）；正式分发以 GitHub Release `client-v1.5.8` 与 `update/client.json` 为准。

**GitHub 自动发布（实际分发版本）**：`release-client.yml` 于 2026-12-26 运行 `51888520718`（run_number 16）成功（head `fcca552`），发布 GitHub Release `client-v1.5.8`（Release id 497989346），资产 `ADeona-v1.5.8.apk` 为 63,864,893 B、SHA-256 `d3d64c24beb250b73217ec9898077ed4f93e13eced7fa4d9b105724403b0a42c`（versionCode 17 / 1.5.8；固定 release keystore 签名证书 `24a4…9fa7f`；内置模型 5.4.0 onnx `7988…f883a` / vocab `193b…89b75` / meta `32f4…97dc`）；工作流随后提交 `update/client.json`（`0a1ccff`，`chore(release): publish client manifest for v1.5.8 [skip ci]`），Pages `/update/client.json` 已返回 1.5.8。v1.5.8 仅调整设置页「隐藏多任务卡片（先上锁，再开启）」文案，逻辑沿用 v1.5.7；v1.5.7 发布版 OTA（1.5.6 release → 1.5.7）已在 API 34 AVD 实测：应用自动检查并下载 1.5.7（60.9 MB，SHA-256 校验一致），系统未知来源授权页 → PackageInstaller “Do you want to update this app?” → UPDATE → “App installed.”，升级后 `versionCode=16` / `1.5.7`、1001 前台、监听已连接、最近任务保留 ADeona 卡片，首页显示新增的后台保活入口。

**GitHub 自动发布历史（v1.5.7、v1.5.6、v1.5.5、v1.4.0）**：v1.5.7 为 `release-client.yml` run `51884534435`（head `21f4d54`，run_number 15）发布的 `client-v1.5.7`（Release id 497964861），资产 63,864,893 B、SHA-256 `f580f9559d4e2fc26a6f15933bbded48c19e1e971b3c09f8303bfae18ccde53a`（versionCode 16 / 1.5.7，内置模型 5.4.0），清单提交 `3fafaaa`；v1.5.6 为 `release-client.yml` run `51793596210`（head `feeae27`）发布的 `client-v1.5.6`，资产 63,864,577 B、SHA-256 `ca2ab74bab66e02a7f0c74793d0b4ecaa04bba8084a96944c50f3f4fb450bc9b`（versionCode 15 / 1.5.6，内置模型 5.4.0），清单提交 `c266ad0`；v1.5.5 为 `release-client.yml` run `51698219406`（head `904399f`）发布的 `client-v1.5.5`，资产 63,864,541 B、SHA-256 `bc74449dea10d20b47337893c69944a98b875ad520ec67afaadd46fc7dbf8e7c`（versionCode 14 / 1.5.5），清单提交 `8928f21`；v1.4.0 为 `release-client.yml` 于 2026-12-23 运行 `51114601567` 成功（head `2f682e4`），从 main 构建并发布 GitHub Release `client-v1.4.0`，资产 `ADeona-v1.4.0.apk` 为 63,864,597 B、SHA-256 `65738daad9a0a57763c6aad44462ac5c7a0fc42bf360a67eed71b8d2461b8934`（versionCode 8 / 1.4.0；固定 release keystore 证书 `24a4…9fa7f`；模型 5.2.0 onnx `2380…2c4f` / vocab `193b…89b75` / meta `746e…2925`）；工作流随后提交 `update/client.json`（`d0ce98b`），Pages `/update/client.json` 已返回 1.4.0。v1.3.1 历史发布为 run `51078711657` / Release `client-v1.3.1` / SHA-256 `eb7679e2fb3541ca15e12dc9a9d46400c0dd4ae615ff79004786a15da32fd804`（`c423874`）；v1.3.0 发布为 run `51072508358` / Release `client-v1.3.0` / SHA-256 `9bca9f02a6c4eca358f8d1aca9f40240000df7031fe2af86bab9a497a7d442e5`。本地 QA 构建与 CI 产物哈希不同（同一源码/同一签名，构建环境差异），因此以 GitHub Release 资产和 `update/client.json` 为实际分发依据。**更新清单缓存**：v1.3.1 起默认基址改为 `https://adeona-feedback.pages.dev/update/`，Pages Worker 对本项目 `update/{config,model,client}.json` 做无缓存代理；发布后上游 raw GitHub 仍有约 2–3 分钟缓存延迟，代理会先返回上一版清单，随后自动返回新版，无需手工 purge。v1.2.1 及更早客户端仍读取 jsDelivr `@main`，可能显示旧版本，首次升级可直接从 GitHub Release 下载。历史验收见 §18（v1.2.0 CI 产物）、§19（v1.2.1）、§20（v1.3.0 三类记录/反馈/模型）、§21（v1.3.1 Pages 更新源）与 §22（v1.4.0 模型误拦修复、Shizuku 权限自愈与一键修复）。

## 模型

模型、数据与评测说明见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) 和 [docs/DATASET.md](docs/DATASET.md)。

- **当前在线模型（v5.4.7，ADeona v1.5.8 APK 内置仍为 v5.4.0；v1.5.3 及之前内置 v5.3.3）**：从 v5.4.6 候选 A warm-start（词表冻结），字符级 TextCNN（embedding 128、4 路卷积 160 通道、kernels 2/3/4/5、538,498 参数），ONNX FP32 2,160,544 B，sha256 `c6d16dbf2f40d91491377bef2a7b49f50b837b200225fcff6582c66bce1fb6e1`，词表 1,319 token，最大输入 160 字符，阈值沿用 0.75。2026-12-30 使用 2026-12-29/30 的 4 个匿名信封反馈（13 条有效行、批内去重 5 → 8 条；按最新标注将 1 条旧「芝麻信用先用后付」label 1 替换为 label 0，跳过 1 条同标签重复）合并有效反馈 40 条（18 广告 / 22 正常；确认广告 14 / 误拦正常 22 / 漏拦广告 4），并新增 v61 54 条难例（24 广告 / 30 正常；沿用 v55–v60）；**全部门禁通过**：locked600 R/FPR/AUC .9337/.0074/.9959，curated275 .9469/.0062/.9985，old269 .9450/.0063/.9985，publicHoldoutEnglish .9302/0/.9980，generatedTest .9611/.0110/.9978；reported-FP 176 行 0 误拦；新 8 条 8/8、合并 40 条 40/40、v61 54/54、v60 54/54、v59 64/64、v58 10/10、v57 12/12、v56 34/34、v55 97/97、v54 85/85 均判对。已发布 `model-v5.4.7`（GitHub Release + Pages 主源/镜像的 `update/model.json`，仅模型热更新，APK 内置不变）；发布后 Pages 核验返回 version 5.4.7，三资产下载大小与 SHA-256 全部一致（证据 `scripts/qa/artifacts/model_web_20261226/pages_547/`）；本轮 4 个反馈 key 已 ack（`requested=4 deleted=4`），复查 KV `item_count=0`。详见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §20 与 [docs/DATASET.md](docs/DATASET.md) §11.20。
- **v5.4.6 历史模型**：从 v5.4.5 候选 A warm-start（词表冻结），结构同上，ONNX FP32 2,160,544 B，sha256 `a159e2b0da593c5cf6f308b2e4c3d4b57bdbae27dccb137977bdf342705a800f`，阈值 0.75。2026-12-29 用 3 个匿名信封反馈（去重合并 34 条：15 广告 / 19 正常；确认广告 12 / 误拦正常 19 / 漏拦广告 3）与 v60 54 条难例微调；**全部门禁通过**：locked600 .9082/.0074/.9955，curated275 .9469/.0062/.9983，old269 .9450/.0063/.9982，publicHoldoutEnglish .8837/0/.9965，generatedTest .9522/.0110/.9976；reported-FP 176 行 0 误拦；反馈 34/34、v60 54/54、v59 64/64、v58 10/10、v57 12/12、v56 34/34、v55 97/97、v54 85/85 均判对。已发布 `model-v5.4.6`，详见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §19 与 [docs/DATASET.md](docs/DATASET.md) §11.19。
- **v5.4.5 历史模型**：从 v5.4.4 候选 A warm-start（词表冻结），结构同上，ONNX FP32 2,160,544 B，sha256 `d45c9159509117940d8a1b76848b0f0bc25945929133bce17ae117009d3a8e96`，阈值 0.75。2026-12-27 用四轮反馈去重合并的 29 条有效反馈（14 广告 / 15 正常；确认广告 11 / 误拦正常 15 / 漏拦广告 3）与 v59 新增 64 条难例微调（同时沿用 v55–v58）；**全部门禁通过**：locked600 .9235/.0099/.9954，curated275 .9381/.0062/.9974，old269 .9358/.0063/.9973，publicHoldoutEnglish .9070/0/.9969，generatedTest .9552/.0116/.9965；reported-FP 176 行 0 误拦；反馈 29/29、v59 64/64、v58 10/10、v57 12/12、v56 34/34、v55 97/97、v54 85/85 均判对。已发布 `model-v5.4.5`，详见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §18 与 [docs/DATASET.md](docs/DATASET.md) §11.18。
- **v5.4.4 历史模型**：从 v5.4.3 候选 A warm-start（词表冻结），结构同上，ONNX FP32 2,160,544 B，sha256 `172faf817050398803be201a21140d6058d1a5d6a011e8a184487ea8e08efc18`，阈值 0.75。2026-12-26 用跨批去重合并的 16 条有效反馈（10 广告 / 6 正常；确认广告 8 / 误拦正常 6 / 漏拦广告 2）与 v57 12 条、v58 10 条难例微调；**全部门禁通过**：locked600 .9184/.0124/.9950，curated275 .9469/.0062/.9969，publicHoldoutEnglish .8837/0/.9965，generatedTest .9488/.0116/.9962；reported-FP 176 行 0 误拦；反馈 16/16、v58 10/10、v57 12/12、v56 34/34、v55 97/97、v54 85/85 均判对。已发布 `model-v5.4.4`，详见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §17 与 [docs/DATASET.md](docs/DATASET.md) §11.17。
- **v5.4.3 历史模型**：从 v5.4.2 候选 A warm-start（词表冻结），结构同上，ONNX FP32 2,160,544 B，sha256 `a6bcd6fa11ac49dc69d63d79109d13caf2b43fa6bf4010331f1ff2cf6a2c22f4`，阈值 0.75。2026-12-26 用三批反馈跨批去重合并的 13 条有效反馈（7 广告 / 6 正常；确认广告 5 / 误拦正常 6 / 漏拦广告 2）与 v57 新增 12 条 QQ 开发者闲聊难例微调；**全部门禁通过**：locked600 .9184/.0124/.9943，curated275 .9558/.0062/.9972，publicHoldoutEnglish .9070/0/.9969，generatedTest .9552/.0128/.9958；reported-FP 176 行 0 误拦；反馈 13/13、v57 12/12、v56 34/34、v55 97/97、v54 85/85 均判对。已发布 `model-v5.4.3`，详见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §16 与 [docs/DATASET.md](docs/DATASET.md) §11.16。
- **v5.4.2 历史模型**：从 v5.4.1 候选 B warm-start（词表冻结），结构同上，ONNX FP32 2,160,544 B，sha256 `d27986b740a6b71c9f6bbea6f97d44cfcaf8bb5da05b86f9774349ca1a219b5b`，阈值 0.75。2026-12-26 用两批合计 11 条有效反馈（7 广告 / 4 正常）与 131 条反馈蓝本扩写难例（v55 97 + v56 34）微调；**全部门禁通过**：locked600 R/FPR/AUC .9541/.0248/.9948，curated275 .9558/.0062/.9955，old269 .9541/.0063/.9954，publicHoldoutEnglish .9302/0/.9984，generatedTest .9738/.0171/.9950；reported-FP 176 行 0 误拦；两批反馈 11/11、v56 34/34、v55 97/97、v54 85/85 均判对。已发布 `model-v5.4.2`，详见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §15 与 [docs/DATASET.md](docs/DATASET.md) §11.15。
- **v5.4.1 历史模型**：候选 B（从 v5.4.0 warm-start，词表冻结），结构同上，ONNX FP32 2,160,544 B，sha256 `4d1873b55e405292906beeda7d9f31b59b019ea0a0b4805cc3c43415c4be01aa`，阈值 0.75。2026-12-26 用 4 封匿名反馈中的 6 条有效记录（确认广告 3 / 误拦正常 1 / 漏拦广告 2）与 97 条 v55 难例微调；**全部门禁通过**：locked600 R/FPR/AUC .9490/.0173/.9942，curated275 .9469/.0062/.9962，publicHoldoutEnglish .9070/0/.9986，generatedTest .9712/.0159/.9960；reported-FP 176 行 0 误拦；真实反馈 6/6、v55 97/97 均判对。已发布 `model-v5.4.1`，详见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §14 与 [docs/DATASET.md](docs/DATASET.md) §11.14。
- **v5.4.0 历史模型（ADeona v1.5.8 APK 内置）**：候选 AB7（0.30×A + 0.70×B 权重融合），结构同上，ONNX FP32 2,160,544 B，词表 1,319 token，默认阈值 0.75。locked600 R/FPR/AUC 为 .9286/.0198/.9896，curated275 为 .9558/.0185/.9969，old269 为 .9541/.0187/.9968，publicHoldoutEnglish 为 .9070/0/.9981，generatedTest 为 .9702/.0290/.9984，reported-FP 176 行 0 误拦；仅 locked600 AUC 差 0.0004 未过 .99 自动门禁，由 lead 手动发布为 `model-v5.4.0`（GitHub Release `model-v5.4.0`，仅模型热更新）。训练新增 85 行公开广告/骚扰文案难例 v54，详见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §13 与 [docs/DATASET.md](docs/DATASET.md) §11.13。
- **v5.3.3 历史模型（ADeona v1.5.3 内置）**：候选 K，结构同上（ONNX 2,160,544 B，词表 1,319）；locked600 R/FPR/AUC 为 .8827/.0198/.9892，新留出200 为 .9500/.0100/.9973，hard519 为 .9248/.0050/.9957，reported-FP 176 行 0 误拦；locked600 AUC 差 0.0008 未过严格自动门禁，由 lead 手动发布为 `model-v5.3.3` 并随 v1.5.1 内置（v1.5.0 起），详见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §12。
- **v5.2.0 历史模型**：字符级 TextCNN（embedding 128、4 路卷积 160 通道、kernels 2/3/4/5、538,498 参数），ONNX FP32 **2,160,544 B（约 2.06 MiB）**，词表 1,319 个 token，最大输入 160 字符；默认阈值 **0.75**（可在 0.50–0.95 调整）。v5.2.0 沿用 v5.0.0 的结构与词表，权重为 2026-12-23 的 Pareto 候选 A，已随 ADeona v1.4.0 集成并发布 `model-v5.2.0`（手动发布与 trade-off 见下）。
- **训练数据**：v5 模板库 165 个族、672 个训练模板，生成 42,000 条训练 / 4,000 条验证 / 4,000 条留出测试，按模板族隔离并经精确去重与 4-gram Jaccard ≥ 0.55 过滤（train/val/test 之间 0 对 exact 或近似重复）；手写评测集 275 条（162 正常 / 113 广告）未参与训练。另用 UCI SMS Spam 公开语料的 469 条英文留出子集（未参与训练/词表/选模/阈值）与 600 条新锁定难例做泛化评估。v5.1.0 在此基础上加入 174 条口语/软广难例与 32 条**合成**三类反馈 fixture 做 warm-start 微调；v5.2.0 再加入最新 5 条用户反馈、74 条误拦评估变体（`ml/locked_eval/reported_fp_20261223.jsonl`，原句可训练、变体仅评估）和 413 条聊天/软广难例（`ml/data/hard_cases_20261223.jsonl`）做 warm-start 微调，额外行按 label 分层重复；原始防泄漏数据与 v1–v4 模型只保留在 `ml/artifacts/` 与文档历史里。
- **v5.4.1 数据补充**：2026-12-26 合并 4 个匿名反馈信封的 6 条有效记录（5 广告 / 1 正常；来自客户端 1.5.1–1.5.5，接收于 2026-12-23～25）与 `ml/data/hard_cases_v55_20261226.jsonl` 的 97 条难例（54 广告 / 43 正常；类别：天文互动 12、社交动态 12、外卖优惠 14、电商节日 16、官方天气预警 22、天气信息 9、普通消息 12）。难例以真实反馈为蓝本扩写，并参考公开推送文案文章与官方气象预警格式；与反馈、既有难例合并为 extra-train 1,278 行，经 guard 剔除 13 条精确重复 / 3 条近似重复后，按正样本 ×10、负样本 ×14 重复加入训练。6 条反馈原文只保存在本地解密产物，未进入测试集。
- **v5.4.2 数据补充**：2026-12-26 第二批匿名反馈共上传 5 封、7 条有效行、去重后采纳 6 条（3 条误报 + 3 条正确广告）；与上一批 6 条合并去重为 11 条（7 广告 / 4 正常；误报 4 / 确认广告 5 / 漏拦 2）。新增 `ml/data/hard_cases_v56_20261226.jsonl` 34 条训练难例（12 条游戏制造/任务完成等系统通知 + 22 条 QQ 风格日常聊天，全部为基于误报蓝本新写的 label 0，不含用户原文）。v56 + 既有难例 + 11 条反馈共加入 extra-train 1,317 行（guard 剔除 13 条精确重复 / 3 条近似重复），正样本 ×10、负样本 ×14 重复后 train=58,454；从 v5.4.1 候选 B warm-start 训练 3 epochs（best epoch 2，696.12 s）。新一批 3 条误报的 p_ad 由基线 .8369/.7960/.8481 降至 .0302/.0349/.0279；v56 34/34、v55 97/97、v54 85/85 与两批反馈 11/11 全对。
- **v5.4.3 数据补充**：2026-12-26 迟到匿名信封 `20261226-085611-eae9b5`（3 条有效行，其中 1 条与此前反馈重复）并入后，三批反馈跨批去重共 13 条有效记录（7 广告 / 6 正常；误报 6 / 确认广告 5 / 漏拦广告 2）。新增 `ml/data/hard_cases_v57_20261226.jsonl` 12 条 QQ 开发者闲聊难例（沿迟到误报蓝本新写的 label 0 模板，不含用户原文）。合并 extra-train 1,331 行（13 反馈 + v55 97 + v56 34 + v57 12 + 历史难例；guard 剔除 13 条精确 / 3 条近似），正样本 ×10、负样本 ×14 过采样；从 v5.4.2 候选 A warm-start 训练 3 epochs（best epoch 2，611.83 s）。上一版仍误报的「玄源 最开始用API我就用的这个，改了几个插件，五六天花了我六百多」`p_ad` 由 0.8271 降至 0.0123；13 条反馈、v56 34、v57 12、v55 97、v54 85 全部判对。
- **v5.4.4 数据补充**：2026-12-26 09:33 UTC 再次收到一个匿名反馈信封 `20261226-093317-ade137`（客户端 1.5.7 / 模型 5.4.1，3 条有效 label-1 麦当劳促销行：炸鸡 5 拼 / 四宫格 / 安格斯套餐），跨批去重后四批合计 16 条（10 广告 / 6 正常；确认广告 8 / 误拦正常 6 / 漏拦广告 2）。新增 `ml/data/hard_cases_v58_20261226.jsonl` 10 条麦当劳组合/优惠宣传蓝本正样本（全部 label 1，派生句，不含用户原文）。合并 extra-train 1,344 行（16 反馈 + v55 97 + v56 34 + v57 12 + v58 10 + 历史难例；guard 剔除 13 条精确 / 3 条近似），正样本 ×10、负样本 ×14 过采样；从 v5.4.3 候选 A warm-start 训练 3 epochs（best epoch 1，593.38 s）。v5.4.3 仍漏拦的「39.9元起！炸鸡5拼吃过瘾！…」`p_ad` 由 0.6599 升至 0.9502（另两条 .985967 / .990215），16 条反馈、v58 10、v57 12、v56 34、v55 97、v54 85 全部判对。
- **v5.4.5 数据补充**：2026-12-27 新增 4 个匿名反馈信封（客户端 1.5.8 / 模型 5.4.4）：16 条有效行，批内去重 3 条后保留 13 条（9 条微信群「项目组」正常聊天误报 + 1 条中国移动 AI豆到期提醒漏拦 + 3 条正确广告：中国移动流量查询、Turrit Telegram 搜索、Google Play 13 项更新）；与已有反馈跨批去重后合计 29 条（14 广告 / 15 正常；确认广告 11 / 误拦正常 15 / 漏拦广告 3）。新增 `ml/data/hard_cases_v59_20261227.jsonl` 64 条难例（30 条微信项目组技术聊天 label 0；18 条电信积分/流量提醒、8 条应用商店更新通知、8 条 Telegram 搜索推广 label 1）。合并 extra-train 1,421 行（29 反馈 + v55 97 + v56 34 + v57 12 + v58 10 + v59 64 + 历史难例；guard 剔除 13 条精确 / 3 条近似），正样本 ×10、负样本 ×14 过采样，train=59,706、val=4,000；从 v5.4.4 候选 A warm-start 训练 3 epochs（best epoch 3，404.89 s）。本轮 13 条 13/13、29 条合并反馈 29/29、v59 64/64 全部判对。
- **v5.4.6 数据补充**：2026-12-27/28 的 3 个匿名信封（客户端 1.5.8 / 模型 5.4.5）共 21 条有效行，批内去重 5 条后保留 16 条（3 广告 / 13 正常；误拦正常 13 / 确认广告 3）；其中 9 条为此前已训练的微信「项目组」聊天重复，真正新增 7 条：2 条麦当劳促销 + 1 条芝麻信用「先用后付」推广（label 1），中国移动流量查询、支付宝交易提醒、美团准时宝/放心吃、微信视讯群通知（label 0）。最新标注中「中国移动流量查询」模板改为正常，与 2 条旧反馈 label 1 冲突；按最新标注优先移除这 2 条旧行后，合并反馈 34 条（15 广告 / 19 正常；确认广告 12 / 误拦正常 19 / 漏拦广告 3），文件 `ml/artifacts/user_feedback_20261229/decoded/feedback_round_combined34.jsonl`。新增 `ml/data/hard_cases_v60_20261229.jsonl` 54 条难例（18 广告 / 36 正常：麦当劳价格促销、支付宝先用后付、支付宝交易提醒、美团订单保障、电信流量查询、微信群通知）；extra-train 接收 1,480 行（34 反馈 + 全部 hard cases 含 v60，guard 剔除 13 精确 / 3 近似），正样本 ×10、负样本 ×14 过采样，train=60,456、val=4,000；从 v5.4.5 候选 A warm-start 训练 3 epochs（best epoch 3，455.67 s）。基线 v5.4.5 对新 16 条 R 1.0 / FPR .3077（4 条误报 p_ad .9894/.8641/.9216/.8165）；本版新 16 条 16/16、合并 34 条 34/34、v60 54/54（FPR 0）全部判对。
- **v5.4.7 数据补充**：2026-12-29/30 的 4 个匿名反馈信封（客户端 1.5.8 / 模型 5.4.6）共 13 条有效行，批内去重 5 条后保留 8 条（4 广告 / 4 正常；确认广告 3 / 漏拦广告 1 / 误拦正常 4）；其中 1 条为此前已标记的「交易提醒」同标签重复，1 条「芝麻信用丨先用后付服务已使用…」旧 label 1 按最新标注替换为 label 0，其余新增样本含天津惠民保推广、文明办移风易俗短信、中国移动 5G 服务评价链接、微信分享新闻与聊天。合并反馈 40 条（18 广告 / 22 正常；确认广告 14 / 误拦正常 22 / 漏拦广告 4）。新增 `ml/data/hard_cases_v61_20261230.jsonl` 54 条难例（24 广告 / 30 正常：保险推广、文明办宣传、电信服务评价；微信私聊/分享文章、支付宝服务通知）。extra-train 接收 1,540 行（40 反馈 + 全部 hard cases 含 v61；guard 剔除 13 精确 / 3 近似），正样本 ×10、负样本 ×14 过采样，train=61,188、val=4,000；从 v5.4.6 候选 A warm-start 训练 3 epochs（best epoch 2，438.31 s）。基线 v5.4.6 对新 8 条 R .75 / FPR .75 / AUC .50（文明办短信 p_ad .1277 漏拦；微信分享 .9330、微信聊天 .7616、先用后付服务通知 .9845 误拦）；本版新 8 条 8/8、合并 40 条 40/40、v61 54/54、v60 54/54 全部判对。
- **独立复算指标（阈值 0.75，275 条手写集）**：accuracy **0.9709**、precision **0.9817**、recall **0.9469**、F1 **0.9640**、FPR **0.0123**、AUC **0.9969**；混淆矩阵 TP=107、FN=6、TN=160、FP=2（原 269 条子集：R 0.9450 / FPR 0.0125 / AUC 0.9968）。相对 v5.1.0 的召回 .9558 下降 0.9pp（少 1 个 TP），是手动发布 v5.2.0 的代价。
- **其他留出集（@0.75）**：生成式测试 4,000 条 R=0.9653 / FPR=0.0134 / AUC=0.9986；公开英文留出 469 条 R=0.9070 / FPR=0 / AUC=0.9955；锁定 600 难例 R=0.7704 / FPR=0.0198 / AUC=0.9727；验证集 4,000 条 R=0.9625 / FPR=0.0033。锁定集是更难的真实口吻测试，召回仍明显偏低（自动门禁要求 R≥.85、AUC≥.99，未通过）；generatedTest 相对 v5.1.0 的 R .9581/FPR .0141 有改善，publicEn 持平（AUC −0.02pp）。
- **阈值选择**：沿用 v5.0.0 的 0.75（依据验证集 F1 选定：@0.75 R 0.9516 / FPR 0.0138 / F1 0.9695；@0.79 R 0.9397 / FPR 0.0094 / F1 0.9651），v5.2.0 **未**在锁定集、公开留出集或手写集上重新拟合阈值；v5.2.0 val 为 @0.75 R 0.9625 / FPR 0.0033。手写评估中误拦仍为 2 条。
- **用户数据回流**：`ml/import_user_docs.py` 可消费 App 导出的三类训练记录 JSONL，做 schema 校验、标签冲突处理、去重和保留集隔离，`--extra-train` 合并后可继续微调；流程见上文“用导出的训练记录文档继续训练”。
- **v5.2.0 发布与权衡**：针对用户新误拦（「刘金宗—九想：卧槽牛逼」等），在 5 个 warm-start 候选（A–E）中选定 Pareto 最佳的 A。目标句 p_ad .858567→.01828，新误拦回归集 74 行被拦 29→0，合并 176 行误拦回归被拦 32→1（fixed 31 / regressed 0）；代价是 curated275/old269 召回各 −0.9pp、locked600 R .7857→.7704（−1.53pp）、FPR .0173→.0198（AUC .9711→.9727）。**发布口径**：自动门禁保持 FAIL（locked600 R/AUC 未达标），自动流水线拒绝发布；lead 在 v1.4.0 中手动发布 A，门禁与阈值均未修改，并披露上述 trade-off。五个候选对比与证据见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §11 与 [docs/DATASET.md](docs/DATASET.md) §11.11。
- **v5.1.0 历史发布与权衡**：针对用户报告的微信误拦（「我去牛逼」「你是独立使用dpsk做的吗」）补充 102 条误拦回归集与 174 条口语/软广难例，并完成 A–E 五个候选的系统实验。选定的 E 使 curated275 / old269 召回分别升至 .9558 / .9541，locked600 召回 .7551→.7857、AUC .9647→.9711、FPR .0297→.0173，误拦回归被拦 4→3 且无新增回归；两条原句概率 .1184/.0828→.0601/.0403。该版本由 lead 在 v1.3.0 中手动发布 E、v1.3.1 沿用，门禁与阈值未修改；指标、A–E 对照与发布记录见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md) §9–§10。
- **详细说明**：模型结构、完整阈值扫描、错误样例见 [docs/MODEL_CARD.md](docs/MODEL_CARD.md)，数据生成与防泄漏见 [docs/DATASET.md](docs/DATASET.md)，独立复算与端到端验收见 [docs/QA_REPORT.md](docs/QA_REPORT.md)。

## 已知限制

- 通知监听依赖系统 `NotificationListenerService`；部分 ROM 在应用被强行停止/深度休眠后会断连，需要允许后台运行。v1.2.1 起会在权限仍开启但监听断开时自动调用 `requestRebind` 重连；v1.4.0 起若通知使用权被撤销且 Shizuku 已授权，60 秒自检会通过 Shizuku 恢复访问再重绑。若未授权 Shizuku 或系统禁止重新绑定，仍需在系统设置中重新开关一次通知使用权。v1.5.6 起，Shizuku 已授权时心跳会自动预授予 `WRITE_SECURE_SETTINGS`，监听设置被清空时可由 60 秒心跳直接写回并校验实际重连；系统 `disallow_listener` 记住的显式禁用无法靠写回设置清除，仍只能由 Shizuku 在线执行 `allow_listener` 或用户在系统设置重新开关解除。
- 最近任务清理防护：v1.5.7 起默认保留最近任务卡片（Manifest `excludeFromRecents="false"`，离开时不结束任务），用户需在厂商多任务界面将 ADeona 锁定；设置页「隐藏多任务卡片（先上锁，再开启）」可恢复该隐藏行为（`setExcludeFromRecents(true)` + 离开时 `finishAndRemoveTask()`）；v1.5.8 仅调整了开关与说明文案，逻辑未变。旧行为下分屏、通知权限/Shizuku/SAF 授权流程期间会暂时保留任务以完成交互；API 34 AVD 的 Quickstep 在直接按最近任务时仍可能短暂显示残留卡片。一键清理、系统「强行停止」、厂商省电策略和极端内存回收仍可能终止进程；应用无法阻止厂商 ROM 的一键清理，只能通过保留最近任务/锁定、自启动、后台无限制和电池白名单提高存活率。常驻通知和系统「正在运行的服务」仍是可观测入口。
- 常驻通知依赖 `POST_NOTIFICATIONS`（Android 13+）与通知总开关；权限被撤销或关闭时，状态栏不会显示通知。v1.4.0 起，保护开启且 Shizuku 已授权时，GuardService 每 60 秒检查一次通知权限、通知总开关、通知使用权与电池白名单，按需通过 Shizuku 恢复并重发常驻通知；未授权 Shizuku 时只能等待系统允许重新授予。手动“一键修复”同样包含通知权限与通知总开关步骤。v1.5.4 起，客户端升级后 Shizuku 授权（API_V23）被系统回收时，GuardService 自愈会自动拉起 Shizuku 授权弹窗并在允许后恢复通知使用权、监听与电池白名单。Android 14 模拟器已实测划掉通知后约 60 秒重发，撤销 POST_NOTIFICATIONS 与通知使用权后由 Shizuku 自动恢复；更低版本仅做代码路径兼容，未做真机/模拟器实测。
- 仅能撤销已出现在通知栏的通知；不能阻止应用内弹窗或开屏广告。
- 模型只判断通知的标题与正文文本；纯图片通知、空文本通知会直接放行。
- 主撤销路径是已授权监听服务的 `cancelNotification`；Shizuku 的 `cmd notification cancel` 只是尽力兜底，Android 14 模拟器实测该子命令不存在，撤销失败会记入记录原因。Shizuku 的核心作用是免 root 完成通知运行时权限/通知总开关 AppOp/通知使用权/电池白名单/Android 15+ 敏感通知 AppOp 授权，并参与保护期间的定时自愈。
- 模型为离线小模型，指标基于自建测试集（见模型卡），与真实线上流量可能存在分布差异；当前 v5.4.7 在锁定 600 难例上召回 0.9337 / FPR 0.0074 / AUC 0.9959，生成式测试 R 0.9611 / FPR 0.0110 / AUC 0.9978，日常聊天与快递通知仍有误报/漏拦，可通过「记录」中的误拦反馈、标记漏拦与阈值调整继续优化。v5.4.7 已通过全部自动门禁（含 locked600 R≥.85、AUC≥.99），但训练样本仍有限，后续需继续积累真实三类反馈与泛化样本。
- release 构建当前未开启代码混淆（`isMinifyEnabled = false`）；在线发布由 `.github/workflows/release-client.yml` 使用固定 release keystore 签名（需配置 4 个签名 secrets，见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) 第 8 节），本地脚本默认仍为 Debug 签名。
