# 模块契约（并行开发必须遵守）

包名：`com.adeona.app`。所有新增 Kotlin 代码使用 Kotlin 2.0.20、JDK 17 target，Compose Material3。

## 1. AI 资产契约（ai-model 产出，android-core 消费）

路径：

- `app/src/main/assets/ai/ad_classifier.onnx`
- `app/src/main/assets/ai/vocab.json`
- `app/src/main/assets/ai/model_meta.json`

### 1.1 `vocab.json`

```json
{
  "version": 1,
  "maxLength": 160,
  "tokens": ["<pad>", "<unk>", "<url>", "<num>", "你", "好", "..."]
}
```

- 数组下标即 token id；`0=<pad>`、`1=<unk>`、`2=<url>`、`3=<num>` 固定。
- 词表由训练集字符统计构建，字符级词表通常 1000–3000 个 token（以实际语料统计为准）；未登录字符映射为 `1`。

### 1.2 `model_meta.json`

```json
{
  "name": "AdeonaTinyCNN",
  "version": "1.0.0",
  "maxLength": 160,
  "vocabSize": 4000,
  "embeddingDim": 64,
  "architecture": "CharTextCNN(kernels=2,3,4,5,channels=96)",
  "quantization": "fp32",
  "threshold": 0.75,
  "inputName": "input_ids",
  "outputName": "logits",
  "labels": ["normal", "ad"],
  "modelSha256": "<sha256 of ad_classifier.onnx>",
  "sizeBytes": 123456,
  "metrics": {
    "accuracy": 0.97,
    "precision": 0.96,
    "recall": 0.95,
    "f1": 0.955,
    "macroF1": 0.96,
    "falsePositiveRate": 0.02,
    "falseNegativeRate": 0.05,
    "auc": 0.99,
    "threshold": 0.75,
    "testSamples": 1000
  }
}
```

### 1.3 ONNX I/O

- 输入：`input_ids`，`int64`，shape `[1, 160]`（batch 固定 1）。
- 输出：`logits`，`float32`，shape `[1, 2]`，顺序 `[normal, ad]`。
- `adProbability = softmax(logits)[1]`。
- ONNX opset ≤ 17，须能被 `onnxruntime-android:1.18.0` 加载；默认导出 fp32（约 0.84 MB）。若做 int8 量化，必须确认 Android 端无 `ConvInteger` 等缺失 kernel，并在真机/模拟器实测加载成功；模型资产总量目标 < 4 MB（不含 ONNX Runtime 库）。

### 1.4 文本归一化与分词（Python/Kotlin 必须逐字节等价）

输入为 `title + " " + body + " " + subText` 拼接后的单个字符串。

1. Unicode NFKC 归一化，转小写（Kotlin `Locale.ROOT`），连续空白折叠为单个空格并 trim。
2. URL 正则：`(?i)\b(?:https?://|www\.)\S+` → 替换为 ` <url> `（前后各一个空格）。
3. 连续数字 `\d{4,}` → 替换为 ` <num> `。
4. 按空格切分；若片段恰为 `<url>` 或 `<num>` 则输出对应 token；否则按 Unicode code point 逐字符输出（中文单字、英文单字母、emoji 单 code point）。
5. 查 `tokens` 表，缺失 → `1`；截断到 `maxLength`；尾部补 `0` 到 `maxLength`。

正则语义以 Python 默认（Unicode）为准：`\b` 与 `\d` 均为 Unicode 语义，空白包含 Unicode 空白（含 U+0085、U+3000 等）；Kotlin 侧必须手写等价实现，不得依赖 Java 默认 ASCII `\s`/`\b`。示例：`看www.x.com` 中的 URL 不满足 `\b` 边界，保持逐字符切分；`点击https://x.com` 同理。训练、Android 运行时、QA 独立实现三者必须一致。

不得在运行时加入任何关键词/正则广告规则；URL、长数字归一化只是通用降噪。

### 1.5 评测与测试用例

- `ml/test_cases.json`：至少 80 条**未参与训练**的用例，格式：
  `[{"text": "...", "label": 0, "category": "normal_chat|normal_sms|normal_otp|normal_bank|hard_negative|ad_sms|ad_push|hard_positive|english_ad|english_normal"}]`
- 必须覆盖：正常验证码/银行/快递/日程/工作/私人聊天；含促销词但实为正常对话的 hard negative；不含典型广告词但实为营销的 hard positive；中英文；短信与应用推送。
- `ml/artifacts/metrics.json`：完整评测指标、混淆矩阵、阈值扫描、数据划分方式、随机种子。
- 训练脚本可复现：`ml/requirements.txt`、`ml/generate_dataset.py`、`ml/train.py`、`ml/export_onnx.py`、`ml/evaluate.py`（文件名可微调但 README 必须给出命令）。

## 2. 核心运行时公共 API（android-core 实现，ui-compose 消费）

命名空间 `com.adeona.app.core`。**以下签名是编译契约，不得改名/改参数。**

### 2.1 `com.adeona.app.core.model.Models.kt`

```kotlin
enum class HistoryAction { BLOCKED, ALLOWED }
enum class FeedbackLabel { NONE, CORRECT, FALSE_POSITIVE }

data class NotificationEvent(
    val packageName: String,
    val appLabel: String,
    val title: String,
    val text: String,
    val bigText: String = "",
    val subText: String = "",
    val category: String? = null,
    val postedAt: Long = System.currentTimeMillis(),
    val isOngoing: Boolean = false,
    val isGroupSummary: Boolean = false,
    val hasReplyAction: Boolean = false,
    val notificationKey: String = "",
    val notificationId: Int = 0,
    val tag: String? = null
)

data class ClassificationResult(
    val isAd: Boolean,
    val adProbability: Float,
    val latencyMs: Long,
    val modelVersion: String,
    val label: String = if (isAd) "广告营销" else "正常消息"
)

data class HistoryItem(
    val id: Long,
    val packageName: String,
    val appLabel: String,
    val title: String,
    val text: String,
    val adProbability: Float,
    val action: HistoryAction,
    val reason: String,
    val timestamp: Long,
    val feedback: FeedbackLabel = FeedbackLabel.NONE,
    val modelVersion: String = ""
)

data class ModelInfo(
    val name: String,
    val version: String,
    val maxLength: Int,
    val vocabSize: Int,
    val architecture: String,
    val quantization: String,
    val sizeBytes: Long,
    val threshold: Float,
    val metrics: Map<String, Double> = emptyMap(),
    val ready: Boolean = false
)

data class AppSettings(
    val enabled: Boolean = true,
    val threshold: Float = 0.75f,
    val monitorAllApps: Boolean = true,
    val monitoredPackages: Set<String> = emptySet(),
    val whitelistedPackages: Set<String> = emptySet(),
    val trustedSenders: Set<String> = emptySet(),
    val storeAllowedHistory: Boolean = false,
    val darkMode: Int = 0, // 0 跟随系统, 1 浅色, 2 深色
    val onboarded: Boolean = false
)

data class ShizukuStatus(
    val installed: Boolean = false,
    val running: Boolean = false,
    val permission: Boolean = false,
    val uid: Int = -1
)

data class ShizukuActionResult(val success: Boolean, val output: String)

data class Stats(
    val totalScanned: Int = 0,
    val totalBlocked: Int = 0,
    val todayBlocked: Int = 0,
    val todayScanned: Int = 0,
    val feedbackCount: Int = 0,
    val falsePositives: Int = 0,
    val correctFeedback: Int = 0
)

data class DashboardState(
    val protectionEnabled: Boolean = true,
    val listenerConnected: Boolean = false,
    val listenerEnabled: Boolean = false,
    val shizuku: ShizukuStatus = ShizukuStatus(),
    val batteryWhitelisted: Boolean = false,
    val modelReady: Boolean = false,
    val modelInfo: ModelInfo? = null,
    val settings: AppSettings = AppSettings(),
    val stats: Stats = Stats(),
    val recent: List<HistoryItem> = emptyList()
)
```

### 2.2 `com.adeona.app.core.ai.AiTextClassifier`

```kotlin
interface AiTextClassifier {
    val modelInfo: StateFlow<ModelInfo?>
    fun initialize()
    /** 同步、线程安全；由调用方放到 Dispatchers.Default。 */
    fun classify(text: String): ClassificationResult
    fun close()
}
```

实现类 `OnnxAdClassifier(context: Context)`，从 assets 加载 `ai/*`；`initialize()` 幂等；任何异常只记录日志并保持 `ready=false`，`classify` 返回 `isAd=false, adProbability=0f`。

### 2.3 `com.adeona.app.core.AppGraph`

```kotlin
object AppGraph {
    lateinit var appContext: Context
        private set
    lateinit var repository: AppRepository
        private set
    lateinit var classifier: AiTextClassifier
        private set
    lateinit var shizuku: ShizukuManager
        private set
    fun init(context: Context)
}
```

`AdeonaApp.onCreate()` 调用 `AppGraph.init(this)`。`AppGraph` 必须可重复 init 而不泄漏（测试友好）。

### 2.4 `com.adeona.app.core.data.AppRepository`

```kotlin
class AppRepository(context: Context) {
    val settings: StateFlow<AppSettings>
    val history: StateFlow<List<HistoryItem>>
    val stats: StateFlow<Stats>
    val dashboard: StateFlow<DashboardState>

    fun updateSettings(transform: (AppSettings) -> AppSettings)
    suspend fun classifyForTest(text: String): ClassificationResult
    fun recordClassification(event: NotificationEvent, result: ClassificationResult, blocked: Boolean, reason: String)
    fun submitFeedback(id: Long, label: FeedbackLabel)
    fun clearHistory()
    fun setPackageWhitelisted(packageName: String, whitelisted: Boolean)
    fun setSenderTrusted(sender: String, trusted: Boolean)
    fun exportFeedbackJsonl(): String
    fun refreshSystemStatus()
    fun onListenerConnected(connected: Boolean)
    fun close()
}
```

- `settings` 持久化到 SharedPreferences；`history` 持久化到 SQLite（数据库名 `adeona.db`）。
- `dashboard` 由 settings/history/stats/Shizuku 状态组合，并在 `refreshSystemStatus()` 后更新；`refreshSystemStatus()` 可安全从主线程调用（内部轻量）。
- `history` 按 `timestamp DESC`；只保存拦截记录（`BLOCKED`），除非 `storeAllowedHistory=true`。
- `submitFeedback`：`CORRECT` 保持/确认广告；`FALSE_POSITIVE` 标记误拦。`stats.feedbackCount/falsePositives/correctFeedback` 从历史表派生。
- `exportFeedbackJsonl()` 每行 `{"text":"...","label":0|1,"source":"feedback|model","app":"...","score":0.93,"timestamp":...}`；仅 `FALSE_POSITIVE → 0`，`CORRECT → 1`，`NONE` 不导出。
- 线程安全：SQLite/SharedPreferences 访问同步；Flow 用 `StateFlow`。

### 2.5 `com.adeona.app.core.policy.NotificationPolicy`

```kotlin
sealed interface PolicyDecision {
    data object Classify : PolicyDecision
    data class Passthrough(val reason: String) : PolicyDecision
}
object NotificationPolicy {
    fun evaluate(event: NotificationEvent, settings: AppSettings, ownPackage: String): PolicyDecision
    fun buildClassifyText(event: NotificationEvent): String
    fun normalizeSender(title: String): String
}
```

跳过（PASSTHROUGH）条件：自身包名；`settings.enabled == false`；`isOngoing`；`isGroupSummary`；分类为 `CATEGORY_CALL / CATEGORY_ALARM / CATEGORY_TRANSPORT / CATEGORY_PROGRESS`；文本为空；`packageName` 在白名单；`!monitorAllApps && packageName !in monitoredPackages`；`normalizeSender(title) in trustedSenders`。系统关键包（`android`, `com.android.systemui`, `com.android.settings`, `com.android.providers.downloads`, `com.android.permissioncontroller`, `com.google.android.permissioncontroller`）默认 PASSTHROUGH。**不得**跳过短信/聊天类通知，也不得用关键词/正则判断广告。

`buildClassifyText`：`title` + ` ` +（`bigText` 非空且包含/长于 `text` 时用 `bigText`，否则 `text`）+ ` ` + `subText`，trim 后折叠空白（含 Unicode 空白，换行/制表符折叠为空格）。`normalizeSender`：trim + 折叠 Unicode 连续空白为单个空格 + lowercase(Locale.ROOT)。

### 2.6 `com.adeona.app.core.shizuku.ShizukuManager`

```kotlin
class ShizukuManager(private val context: Context) {
    val status: StateFlow<ShizukuStatus>
    fun refresh()
    fun requestPermission(requestCode: Int = 1001)
    fun addPermissionListener(listener: Shizuku.OnRequestPermissionResultListener)
    fun removePermissionListener(listener: Shizuku.OnRequestPermissionResultListener)
    fun isNotificationListenerEnabled(): Boolean
    fun grantNotificationListener(): ShizukuActionResult
    fun grantSensitiveNotificationAppOp(): ShizukuActionResult
    fun whitelistBattery(): ShizukuActionResult
    fun isBatteryWhitelisted(): Boolean
    /** 可选增强；不可用时返回 false，不抛异常。 */
    fun cancelViaShizuku(packageName: String, tag: String?, id: Int): Boolean
    fun close()
}
```

- `grantNotificationListener()`：通过 Shizuku shell 执行 `cmd notification allow_listener com.adeona.app/com.adeona.app.service.AdGuardListenerService`，随后调用 `NotificationListenerService.requestRebind(...)`。Android 13+ 可追加 `appops set com.adeona.app RECEIVE_SENSITIVE_NOTIFICATIONS allow`。
- `whitelistBattery()`：`dumpsys deviceidle whitelist +com.adeona.app`。
- Shizuku 未运行/无权限时返回 `ShizukuActionResult(false, "原因")`，不崩溃。
- `ShizukuManager` 不得持有 Activity；权限申请由 UI 调用 `requestPermission()`。

### 2.7 `com.adeona.app.service.AdGuardListenerService`

- 继承 `NotificationListenerService`，`onListenerConnected/onListenerDisconnected` 更新 `AppGraph.repository.onListenerConnected(...)`。
- `onNotificationPosted`：构建 `NotificationEvent`（从 `sbn.notification.extras` 取 `EXTRA_TITLE / EXTRA_TEXT / EXTRA_BIG_TEXT / EXTRA_SUB_TEXT`，flags 取 `FLAG_ONGOING_EVENT`、`FLAG_GROUP_SUMMARY`；`category = sbn.notification.category`；`tag = sbn.tag`；`notificationId = sbn.id`；`key = sbn.key`）。
- 通过 `NotificationPolicy.evaluate`；`Classify` 时在 `Dispatchers.Default` 上 `classifier.classify(text)`，若 `adProbability >= settings.threshold` 则 `cancelNotification(sbn.key)`（可再尝试 `shizuku.cancelViaShizuku`，不阻塞主路径）并 `repository.recordClassification(..., blocked=true, reason="AI 判定为广告营销 (p=0.93)")`；否则 `recordClassification(..., blocked=false, reason="AI 判定为正常消息 (p=0.05)")`。
- 异常必须捕获，fail-open；不要在主线程做推理。

## 3. UI 契约（ui-compose 消费）

- `MainActivity` 使用 `enableEdgeToEdge()`、`setContent { AdeonaTheme { AppRoot() } }`。
- `AppViewModel : AndroidViewModel` 从 `AppGraph.repository`、`AppGraph.shizuku`、`AppGraph.classifier` 取数据；`StateFlow` 用 `collectAsStateWithLifecycle()`。
- 四个底部标签：`首页`、`记录`、`实验室`、`设置`。图标用 Material Icons（禁止 emoji 当图标），触控目标 ≥48dp，支持深色模式与系统字体缩放。
- 首页：保护总开关（`updateSettings { copy(enabled = ...) }`）；状态卡（Shizuku、通知使用权、AI 模型、电池优化）；“一键授权/修复”按钮调用 `shizuku.grantNotificationListener()`、`grantSensitiveNotificationAppOp()`、`whitelistBattery()`；今日/累计统计；最近拦截列表。
- 记录：全部拦截记录，展示应用、标题、正文、概率、时间、模型版本；“准确”/“误拦”反馈（`submitFeedback`）；“信任此发送方”（`setSenderTrusted`）；清空记录（二次确认）。
- 实验室：输入文本 → `repository.classifyForTest(text)` → 展示正常/广告、概率、耗时、模型版本；提供 4–6 条示例文本按钮（普通短信、验证码、广告短信、应用营销、含促销词的私人对话）。同时展示模型卡（名称/版本/大小/阈值/指标）。
- 设置：阈值滑块（0.50–0.95，步进 0.01，说明阈值越高越不容易误拦）；监控范围（全部应用 / 仅选定应用）；已安装应用白名单；深色模式；导出反馈 JSONL（分享/复制）；隐私声明（无 INTERNET 权限、全离线）；模型信息。
- 权限操作结果用 Snackbar 提示；Shizuku 权限请求通过 `DisposableEffect` 注册/注销 `OnRequestPermissionResultListener`。

## 4. QA 契约（qa-verify）

- 独立验证 ONNX 资产：输入输出名/shape/dtype、opset、量化、大小、SHA256、`vocab.json` 与 `model_meta.json` 一致性。
- 用 Python onnxruntime 跑 `ml/test_cases.json` 与边界用例，输出混淆矩阵、误拦率、漏拦率；核对与 `model_meta.json` 指标一致。
- 编写/运行 JVM 单测（tokenizer/policy 纯逻辑）与模拟器端到端冒烟脚本（安装 APK、`adb shell cmd notification post` 发测试通知、检查拦截与 UI 截图）。
- 输出 `docs/QA_REPORT.md`，列出通过项、失败项、未验证项（如无真机 Shizuku 时的限制）与复现命令。
