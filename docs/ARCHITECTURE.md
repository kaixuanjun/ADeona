# ADeona — 架构与模块边界

## 目标

ADeona 是一个纯端侧、离线运行的 Android 广告通知过滤器：

- 用 `NotificationListenerService` 读取通知标题/正文；
- 用打包在 APK 内的小体积神经网络（ONNX Runtime Android）判断“广告营销 / 正常消息”；
- 达到阈值时立即撤销通知（`cancelNotification(key)`），正常消息完全放行；
- 用 Shizuku（非 root，adb shell 身份）完成通知使用权授予、电池白名单、敏感通知 AppOp，以及可选的系统级撤销兜底；
- 应用不申请 `INTERNET` 权限，消息文本永不离开设备；
- 拦截历史与用户“误拦 / 准确”反馈保存在本地 SQLite，可导出 JSONL 用于后续迭代；
- 被 AI 放行的通知另存最近 200 条到 `allowed_recent`（记录页「未拦截」）；用户标记的漏拦消息写入本机 JSONL 待导出文档，导出后清空，用于下一轮训练。

## 运行时数据流

```
NotificationListenerService.onNotificationPosted(sbn)
        │  主线程外的 Coroutine (Dispatchers.Default)
        ▼
NotificationEvent（title/text/bigText/subText/package/category/flags）
        │
        ▼
NotificationPolicy.evaluate(event, settings)  ──► PASSTHROUGH（跳过：自身/常驻/组摘要/通话闹钟/白名单/未监控）
        │ CLASSIFY
        ▼
OnnxAdClassifier.classify(title + bigText/text + subText)
        │  CharTokenizer → ONNX [1,160] int64 → logits[normal, ad] → softmax
        ▼
adProbability >= settings.threshold ?
        ├─ 是 → cancelNotification(key) [+ 可选 Shizuku 兜底] → 写入 history(BLOCKED) → 计数
        └─ 否 → 放行 → 写 allowed_recent（最多最近 200 条）并增加计数
```

模型缺失或推理异常时 **fail-open**：不拦截、不写 history，避免误伤正常消息；放行结果仍会写入 `allowed_recent`，便于用户发现漏拦。

## 记录页：未拦截列表与漏拦文档

- 数据层：`AppRepository.recordClassification` 在 `blocked=false` 且模型给出结论时写入 `allowed_recent`（按 `notificationKey` 去重保持 id 稳定，裁剪到最近 200 条）；`blocked=true` 的 history 逻辑不变。数据库 `DB_VERSION=2`，`onUpgrade` 只 `CREATE TABLE IF NOT EXISTS`，不删旧表。
- 漏拦文档：`core/data/MissedAdDocument.kt` 负责 JSONL 行编码/解析/upsert/remove；`AppRepository.markMissed(id, missed)` 原子写 `filesDir/missed_ads_pending.jsonl`（`.tmp`→rename），`/exportMissedDocument(uri)` 通过 `ContentResolver.openOutputStream(uri, \"wt\")` 导出，成功后清空文档与 `markedIds`（未拦截列表保留），失败保留文档并抛异常；启动时恢复已标记状态并容忍损坏文件。行 schema 含 `label=1`、`source=\"missed_ad\"`、`app/package/score/timestamp/model_version/notification_id`。
- UI：`HistoryScreen` 双列表切换（已拦截 / 未拦截），未拦截卡片展示应用、概率、标题正文、模型版本与「标记为漏拦」按钮；顶部卡片显示待导出条数，`CreateDocument(\"application/octet-stream\")` 发起 SAF 导出，导出中禁用重复点击。`AppViewModel` 在 IO 线程调用仓库并用 Snackbar 报告成功/失败；`clearHistory` 同时清空未拦截列表但保留待导出文档，清空确认弹窗已如实说明。

## 常驻状态与后台

- `service/GuardService.kt`：保护开启时的前台服务，使用低重要性通知频道 `adeona_guard`（ID 1001），由 `GuardStatus.guardStatusLine(dashboard)` 生成状态文案，并订阅 `repository.dashboard` 刷新通知。Android 14+ 使用 `specialUse` 类型（`PROPERTY_SPECIAL_USE_FGS_SUBTYPE=notification_filter_guard`）；API 29–33 显式以 `FOREGROUND_SERVICE_TYPE_NONE` 进入前台，API 26–28 使用两参数 API。
- 启动/停止：`MainActivity.onStart` 调用 `GuardService.sync`；`AppViewModel.setProtectionEnabled` 在开关变化时同步启停；通知上的「暂停保护」由 `GuardActionReceiver` 将设置置为 `enabled=false` 并停止服务；`BootReceiver` 在 `BOOT_COMPLETED` / `MY_PACKAGE_REPLACED` 后尝试恢复。服务返回 `START_STICKY`，被系统回收后会按当前设置尝试重建。
- 通知与监听自愈（v1.2.1）：Android 14 及部分厂商 ROM 允许用户划掉前台服务通知，但服务继续运行；`GuardService` 因此每 60 s 强制 `repostNotification()` 重发常驻通知（绕过状态文案去重），保证通知消失后自动恢复。`service/ListenerConnection.kt` 统一封装 `NotificationListenerService.requestRebind`（10 s 节流），在权限仍开启但 `dashboard.listenerConnected == false` 时请求系统重新绑定：`GuardService` 启动时立即检查并每 60 s 复检，`AppViewModel.refreshSystemStatus()`（首页刷新、回到前台）调用 `reconnectIfNeeded(force = true)`，`BootReceiver` 恢复服务后也请求一次。`AdGuardListenerService.onListenerDisconnected()` 立即重绑并按 2 s/8 s/20 s 退避重试，`onDestroy()` 在权限仍开启时再次请求重绑；`onListenerConnected()` 调 `GuardService.sync()` 确保常驻通知在进程被重建后恢复。首页未连接文案说明会自动重连，按钮「重新连接」触发刷新。
- 最近任务隐藏：Manifest 声明 `android:excludeFromRecents="true"` 并在 `MainActivity` 运行时对任务调用 `setExcludeFromRecents(true)`；`onTopResumedActivityChanged(false)`（打开最近任务时先触发）、`onPause`、`onUserLeaveHint`、`onStop` 中调用 `finishAndRemoveTask()` 移除任务。`ui/util/TaskGuard.kt` 的 `ExternalFlowGuard` 在通知权限请求、Shizuku 授权、SAF 导出期间保持计数，避免这些外部流程导致任务被结束；`onResume` 返回后重置保护；分屏时保留界面；离开应用后再次移除任务。常驻服务独立运行，不受影响；系统设置中的强行停止、厂商省电策略或极端内存回收仍可能终止进程，常驻通知和系统「正在运行的服务」仍然可见。
- 通知权限：Android 13+ 由 `MainActivity` 请求 `POST_NOTIFICATIONS`；拒绝时前台服务仍可运行，但状态栏不显示通知。`GuardStatus` 文案只报告可观测状态（监听/模型/Shizuku/今日拦截数），不把「前台服务在运行」误写成「拦截已可用」。

## 模块边界与写入范围

| 模块 | 负责人 | 写入范围 |
|---|---|---|
| 工程骨架/集成/文档 | lead | 根 Gradle 文件、`app/build.gradle.kts`、`AndroidManifest.xml`、`docs/**`、`README.md`、`scripts/**`（集成脚本） |
| AI 模型与数据 | ai-model | `ml/**`、`app/src/main/assets/ai/**`、`docs/MODEL_CARD.md`、`docs/DATASET.md` |
| 核心运行时 | android-core | `app/src/main/java/com/adeona/app/AdeonaApp.kt`、`.../core/**`、`.../service/**`、`.../shizuku/**`、`app/src/test/java/com/adeona/app/core/**` |
| Compose UI | ui-compose | `app/src/main/java/com/adeona/app/MainActivity.kt`、`.../ui/**`、`app/src/main/res/drawable/**`（新增 UI 图标）、`app/src/main/res/values/strings.xml`（追加） |
| QA/验收 | qa-verify | `app/src/test/java/com/adeona/app/qa/**`、`app/src/androidTest/**`、`docs/QA_REPORT.md`、`scripts/qa/**` |

公共契约见 `docs/CONTRACTS.md`。需要修改他人范围时先发消息协调；共享任务以 `team_task_*` 为准。

## 非 root 提权说明

Shizuku 以 adb shell（UID 2000）运行，不能把普通应用直接变成系统应用。ADeona 对 Shizuku 的使用分两层：

1. **可靠层（默认）**：通过 Shizuku 执行 shell 命令，自动完成 `cmd notification allow_listener` 通知使用权授予、`dumpsys deviceidle whitelist` 电池白名单、`appops set ... RECEIVE_SENSITIVE_NOTIFICATIONS allow`。实际撤销通知由已授权的 `NotificationListenerService.cancelNotification(key)` 完成（Android 官方能力，无需 root）。
2. **增强层（尽力兜底）**：主撤销路径是已授权监听服务的 `NotificationListenerService.cancelNotification(key)`；撤销后 250 ms 用 `activeNotifications` 确认，仍未撤销时再通过 Shizuku 执行 `cmd notification cancel <id> <package>`。该 shell 子命令在 Android 14 模拟器上不存在（`Unknown command: cancel`），失败会记入历史原因，不影响主路径。

这样既满足“非 root + Shizuku 提权”，又不把核心拦截能力绑在易碎的隐藏 API 上。Shizuku 的核心价值是免 root 完成通知使用权、电池白名单与 Android 15+ 敏感通知 AppOp 授权。
