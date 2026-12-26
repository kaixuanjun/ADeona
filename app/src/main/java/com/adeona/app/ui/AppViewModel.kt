package com.adeona.app.ui

import android.app.Application
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.adeona.app.BuildConfig
import com.adeona.app.core.AppGraph
import com.adeona.app.core.feedback.FeedbackUploadResult
import com.adeona.app.core.feedback.FeedbackUploader
import com.adeona.app.core.model.AppSettings
import com.adeona.app.core.model.ClassificationResult
import com.adeona.app.core.model.DashboardState
import com.adeona.app.core.model.FeedbackLabel
import com.adeona.app.core.model.HistoryItem
import com.adeona.app.core.model.MissedDocumentState
import com.adeona.app.core.model.ModelInfo
import com.adeona.app.core.model.PassedNotification
import com.adeona.app.core.model.ShizukuActionResult
import com.adeona.app.core.system.OemBackgroundSettings
import com.adeona.app.core.update.UpdateUiState
import com.adeona.app.service.GuardService
import com.adeona.app.service.ListenerConnection
import com.adeona.app.ui.util.ExternalFlowGuard
import com.adeona.app.ui.util.shouldKeepExternalFlowGuard
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import rikka.shizuku.Shizuku
import java.text.Collator
import java.util.Locale
import kotlin.math.roundToInt

/** 实验室页状态：输入文本、判断中标记、最近一次结果与输入错误。 */
data class LabUiState(
    val input: String = "",
    val loading: Boolean = false,
    val result: ClassificationResult? = null,
    val error: String? = null,
)

/** 从 PackageManager 查询到的带启动器入口的应用（已排除本应用）。 */
data class InstalledApp(
    val packageName: String,
    val label: String,
)

/** 导出反馈后请求界面通过 ACTION_SEND 分享的载荷。 */
data class ShareRequest(
    val jsonl: String,
    val count: Int,
)

/**
 * 界面唯一的 ViewModel：从 [AppGraph] 取 repository / shizuku / classifier，
 * 只暴露 StateFlow 与事件流，界面不直接访问数据库。
 */
class AppViewModel(application: Application) : AndroidViewModel(application) {

    private val repository = AppGraph.repository
    private val shizuku = AppGraph.shizuku
    private val classifier = AppGraph.classifier
    private val updateManager = AppGraph.updateManager

    val dashboard: StateFlow<DashboardState> = repository.dashboard
    val history: StateFlow<List<HistoryItem>> = repository.history
    val settings: StateFlow<AppSettings> = repository.settings
    val modelInfo: StateFlow<ModelInfo?> = classifier.modelInfo

    /** 自动更新状态（客户端 APK + 离线模型），只读透传 UpdateManager 的唯一状态源。 */
    val updateState: StateFlow<UpdateUiState> = updateManager.state

    /** 最近由 AI 放行、未拦截的通知（最多 200 条）。 */
    val passedNotifications: StateFlow<List<PassedNotification>> = repository.passedNotifications
    /**
     * 训练记录文档状态：待导出条数 + 已标记的放行通知 id（漏拦） + 已标记的反馈行 id（误拦 / 准确）。
     */
    val missedDocument: StateFlow<MissedDocumentState> = repository.missedDocument

    private val _missedExporting = MutableStateFlow(false)
    /** 训练记录文档导出进行中（防止重复点击）。 */
    val missedExporting: StateFlow<Boolean> = _missedExporting.asStateFlow()

    private val _missedUploading = MutableStateFlow(false)
    /** 一键反馈上传进行中（禁用按钮并显示进度）。 */
    val missedUploading: StateFlow<Boolean> = _missedUploading.asStateFlow()

    /**
     * 反馈写入串行锁：快速连点（例如 准确 → 误拦 → 恢复到未标记）时按点击顺序依次落盘，
     * 保证训练记录文档与数据库中的反馈标签最终一致。
     */
    private val feedbackMutex = Mutex()

    private val _missedUploadError = MutableStateFlow<String?>(null)
    /** 最近一次一键反馈的失败原因（在弹窗内展示；下次打开弹窗或重试时清空）。 */
    val missedUploadError: StateFlow<String?> = _missedUploadError.asStateFlow()

    private val _labState = MutableStateFlow(LabUiState())
    val labState: StateFlow<LabUiState> = _labState.asStateFlow()

    private val _installedApps = MutableStateFlow<List<InstalledApp>>(emptyList())
    val installedApps: StateFlow<List<InstalledApp>> = _installedApps.asStateFlow()

    private val _appsLoading = MutableStateFlow(false)
    val appsLoading: StateFlow<Boolean> = _appsLoading.asStateFlow()

    private val _repairing = MutableStateFlow(false)
    val repairing: StateFlow<Boolean> = _repairing.asStateFlow()

    private val _messages = Channel<String>(Channel.BUFFERED)
    /** 一次性操作结果（Snackbar）。 */
    val messages: Flow<String> = _messages.receiveAsFlow()

    private val _shareRequests = Channel<ShareRequest>(Channel.BUFFERED)
    /** 需要界面用 ACTION_SEND 分享的导出数据。 */
    val shareRequests: Flow<ShareRequest> = _shareRequests.receiveAsFlow()

    init {
        refreshSystemStatus()
        reloadInstalledApps()
    }

    // ---------------------------------------------------------------------
    // 系统状态与 Shizuku
    // ---------------------------------------------------------------------

    /** onResume、手动刷新、授权页返回后调用：刷新运行条件并请求系统重连已授权但断开的监听服务。 */
    fun refreshSystemStatus() {
        runCatching { repository.refreshSystemStatus() }
        // 权限已开启但连接回调丢失时，仅刷新 UI 不会恢复监听；向系统请求重新绑定。
        runCatching { ListenerConnection.reconnectIfNeeded(getApplication(), force = true) }
    }

    fun setProtectionEnabled(enabled: Boolean) {
        repository.updateSettings { it.copy(enabled = enabled) }
        val guardStarted = GuardService.sync(getApplication())
        when {
            !enabled -> _messages.trySend("保护已暂停，通知将全部放行")
            guardStarted -> _messages.trySend("保护已开启")
            else -> _messages.trySend("保护已开启，但常驻通知启动受限（可能被系统后台限制），请稍后在首页或系统设置中检查")
        }
    }

    fun addShizukuPermissionListener(listener: Shizuku.OnRequestPermissionResultListener) {
        runCatching { shizuku.addPermissionListener(listener) }
    }

    fun removeShizukuPermissionListener(listener: Shizuku.OnRequestPermissionResultListener) {
        runCatching { shizuku.removePermissionListener(listener) }
    }

    /** 由界面在点击「授予权限 / 启动 Shizuku」时调用。 */
    fun requestShizukuPermission() {
        // Shizuku 授权弹窗期间保留任务，避免 Activity 被“离开即移除最近任务”逻辑提前结束。
        ExternalFlowGuard.begin()
        runCatching { shizuku.requestPermission(SHIZUKU_REQUEST_CODE) }
            .onFailure {
                ExternalFlowGuard.end()
                _messages.trySend("发起 Shizuku 授权请求失败：${it.message ?: "请确认 Shizuku 正在运行"}")
            }
    }

    /** Shizuku 权限回调（可能在 binder 线程），统一回到主线程刷新状态。 */
    fun onShizukuPermissionResult(requestCode: Int, grantResult: Int) {
        if (requestCode != SHIZUKU_REQUEST_CODE) return
        ExternalFlowGuard.end()
        val granted = grantResult == PackageManager.PERMISSION_GRANTED
        viewModelScope.launch {
            withContext(Dispatchers.IO) { runCatching { shizuku.refresh() } }
            repository.refreshSystemStatus()
            _messages.trySend(if (granted) "Shizuku 权限已授予，可以执行一键修复" else "Shizuku 权限未授予，请重新授权")
        }
    }

    /** 打开 Shizuku 应用（未运行时用于启动服务）。 */
    fun openShizukuApp() {
        val context = getApplication<Application>()
        val launchIntent = context.packageManager.getLaunchIntentForPackage(SHIZUKU_PACKAGE)
        if (launchIntent == null) {
            _messages.trySend("未找到 Shizuku 应用，请先安装 Shizuku")
            return
        }
        launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        runCatching { context.startActivity(launchIntent) }
            .onFailure { _messages.trySend("打开 Shizuku 失败：${it.message ?: "未知错误"}") }
    }

    /** 打开系统「通知使用权 / 设备与应用通知」监听设置页。 */
    fun openNotificationListenerSettings() {
        val context = getApplication<Application>()
        val intent = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        runCatching { context.startActivity(intent) }
            .onFailure {
                val fallback = Intent(Settings.ACTION_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                runCatching { context.startActivity(fallback) }
                    .onFailure { _messages.trySend("无法打开系统设置，请手动在系统设置中授予通知使用权") }
            }
    }

    /** 打开本应用的系统通知设置页（通知权限、通知渠道、状态栏常驻通知）。 */
    fun openAppNotificationSettings() {
        val context = getApplication<Application>()
        val intent = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
            .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        runCatching { context.startActivity(intent) }
            .onFailure {
                val fallback = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
                    .setData(Uri.fromParts("package", context.packageName, null))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                runCatching { context.startActivity(fallback) }
                    .onFailure { _messages.trySend("打开通知设置失败，请手动在系统设置中打开本应用的通知设置") }
            }
    }

    /** 打开系统电池优化设置页。 */
    fun openBatteryOptimizationSettings() {
        val context = getApplication<Application>()
        val intent = Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        runCatching { context.startActivity(intent) }
            .onFailure { _messages.trySend("无法打开电池优化设置，请在系统设置中手动关闭电池优化") }
    }

    /** 不依赖 Shizuku 申请忽略电池优化：直接弹系统确认框；失败则回退到电池优化列表。 */
    fun requestIgnoreBatteryOptimization() {
        val context = getApplication<Application>()
        val pm = context.getSystemService(PowerManager::class.java)
        if (pm?.isIgnoringBatteryOptimizations(context.packageName) == true) {
            repository.refreshSystemStatus()
            _messages.trySend("已在电池优化白名单中")
            return
        }
        val intent = Intent(
            Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
            Uri.parse("package:${context.packageName}"),
        ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val launched = runCatching { context.startActivity(intent) }.isSuccess
        if (!launched) {
            openBatteryOptimizationSettings()
        }
    }

    /** 打开厂商自启动/后台管理页（适配常见国产 ROM），失败时回退到应用详情。 */
    fun openOemBackgroundSettings() {
        val context = getApplication<Application>()
        if (!OemBackgroundSettings.open(context)) {
            _messages.trySend("打开后台管理页失败，请在系统设置 → 应用 → ADeona 中手动允许自启动并设为无限制")
        }
    }

    /** 是否在离开应用后主动结束并移除最近任务卡片。 */
    fun setRemoveFromRecentsOnLeave(remove: Boolean) {
        repository.updateSettings { it.copy(removeFromRecentsOnLeave = remove) }
    }

    /**
     * 一键修复：依次恢复通知运行时权限、通知总开关、通知使用权、敏感通知 app-op
     * 与电池白名单；随后 restart/sync 常驻服务并刷新状态，用 Snackbar 汇总结果。
     */
    fun repairAll() {
        if (_repairing.value) return
        viewModelScope.launch {
            _repairing.value = true
            val results: List<Pair<String, ShizukuActionResult>> = withContext(Dispatchers.IO) {
                val steps = mutableListOf<Pair<String, ShizukuActionResult>>()
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    steps += STEP_POST_NOTIFICATIONS to runStep { shizuku.grantPostNotificationPermission() }
                }
                steps += STEP_NOTIFICATION_APPOP to runStep { shizuku.grantPostNotificationAppOp() }
                steps += STEP_LISTENER to runStep { shizuku.grantNotificationListener() }
                if (Build.VERSION.SDK_INT >= 35) {
                    steps += STEP_APPOP to runStep { shizuku.grantSensitiveNotificationAppOp() }
                }
                steps += STEP_BATTERY to runStep { shizuku.whitelistBattery() }
                runCatching { shizuku.refresh() }
                steps
            }
            repository.refreshSystemStatus()
            runCatching { GuardService.sync(getApplication()) }
            runCatching { ListenerConnection.reconnectIfNeeded(getApplication(), force = true) }
            _repairing.value = false
            val okCount = results.count { it.second.success }
            if (okCount == results.size) {
                _messages.trySend("一键修复完成：通知权限、通知总开关、通知使用权、敏感通知权限、电池白名单全部成功")
            } else {
                val failed = results.filterNot { it.second.success }
                    .joinToString("、") { "${it.first}（${it.second.output.ifBlank { "失败" }}）" }
                _messages.trySend("修复完成 $okCount/${results.size} 项；未成功：$failed。请确认 Shizuku 正在运行并已授权")
            }
        }
    }

    /** 将本应用加入电池优化白名单：Shizuku 就绪时直修，否则直接弹系统确认框。 */
    fun whitelistBattery() {
        val context = getApplication<Application>()
        val pm = context.getSystemService(PowerManager::class.java)
        if (pm?.isIgnoringBatteryOptimizations(context.packageName) == true) {
            repository.refreshSystemStatus()
            _messages.trySend("已在电池优化白名单中")
            return
        }
        val sz = repository.dashboard.value.shizuku
        if (!sz.running || !sz.permission) {
            requestIgnoreBatteryOptimization()
            return
        }
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) { runStep { shizuku.whitelistBattery() } }
            repository.refreshSystemStatus()
            if (result.success) {
                _messages.trySend("已加入电池优化白名单")
            } else {
                requestIgnoreBatteryOptimization()
                _messages.trySend(
                    "Shizuku 直修未成功：${result.output.ifBlank { "未知原因" }}；已改为请求系统弹窗授权"
                )
            }
        }
    }

    /** 模型未就绪时重试加载（initialize 幂等，放到 IO 线程）。 */
    fun reloadModel() {
        viewModelScope.launch {
            _messages.trySend("正在重新加载模型…")
            withContext(Dispatchers.IO) { runCatching { classifier.initialize() } }
            repository.refreshSystemStatus()
            _messages.trySend(if (dashboard.value.modelReady) "模型已就绪" else "模型仍未就绪，请确认安装包内的模型资产完整")
        }
    }

    private inline fun runStep(block: () -> ShizukuActionResult): ShizukuActionResult =
        runCatching(block).getOrElse { ShizukuActionResult(false, it.message ?: "执行失败") }

    // ---------------------------------------------------------------------
    // 记录与反馈
    // ---------------------------------------------------------------------

    /**
     * 提交「准确 / 误拦」反馈或「恢复到未标记」。
     * 核心层在 IO 落盘时同步更新数据库与训练记录文档，并返回 Boolean 结果；
     * 这里按结果给出 Snackbar：成功时明确“已加入训练文档 / 已从待导出文档移除”，
     * 写盘失败或记录已不存在时提示保存失败，不给出误导性的成功提示。
     */
    fun submitFeedback(id: Long, label: FeedbackLabel) {
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                feedbackMutex.withLock { runCatching { repository.submitFeedback(id, label) } }
            }
            result.onSuccess { saved ->
                if (!saved) {
                    _messages.trySend(
                        when (label) {
                            FeedbackLabel.CORRECT,
                            FeedbackLabel.FALSE_POSITIVE -> "保存失败：未能写入训练文档或记录已不存在，请重试"
                            FeedbackLabel.NONE -> "恢复失败：未能从待导出文档移除或记录已不存在，请重试"
                        }
                    )
                } else {
                    _messages.trySend(
                        when (label) {
                            FeedbackLabel.CORRECT -> "已加入训练文档：准确"
                            FeedbackLabel.FALSE_POSITIVE -> "已加入训练文档：误拦，可在此条记录上信任该发送方"
                            FeedbackLabel.NONE -> "已恢复到未标记，已从待导出文档移除"
                        }
                    )
                }
            }.onFailure { error ->
                _messages.trySend("保存反馈失败：${error.message?.takeIf { it.isNotBlank() } ?: "未知错误"}")
            }
        }
    }

    /** 误拦后信任发送方：以通知标题作为发送方标识，策略层会做 normalizeSender。 */
    fun trustSender(title: String) {
        val sender = title.trim()
        if (sender.isEmpty()) {
            _messages.trySend("该通知没有可信任的发送方标题")
            return
        }
        runCatching { repository.setSenderTrusted(sender, true) }
            .onFailure { _messages.trySend("设置信任发送方失败：${it.message ?: "未知错误"}"); return }
        val shortName = if (sender.length > 18) sender.take(18) + "…" else sender
        _messages.trySend("已信任发送方「$shortName」，其通知将直接放行")
    }

    fun clearHistory() {
        runCatching { repository.clearHistory() }
            .onFailure { _messages.trySend("清空记录失败：${it.message ?: "未知错误"}"); return }
        _messages.trySend("已清空全部拦截记录")
    }

    /**
     * 标记 / 取消标记一条 AI 放行的通知为漏拦广告。
     * 标记时核心层会立即把消息内容写入本机待导出的训练记录文档；取消时移除对应行。
     */
    fun setMissed(id: Long, missed: Boolean) {
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching { repository.markMissed(id, missed) }
            }
            result.onSuccess { changed ->
                if (!changed) {
                    _messages.trySend(
                        if (missed) "标记失败：这条通知可能已过期，或本机待导出文档写入失败"
                        else "取消失败：这条通知可能已过期，或本机待导出文档写入失败"
                    )
                } else {
                    _messages.trySend(
                        if (missed) "已记录为漏拦，已写入待导出文档"
                        else "已取消漏拦，已从待导出文档移除"
                    )
                }
            }.onFailure { error ->
                _messages.trySend("更新漏拦标记失败：${error.message ?: "未知错误"}")
            }
        }
    }

    /**
     * 导出训练记录文档（漏拦 / 误拦 / 准确三类已标记样本）到用户通过 SAF 选定的位置，
     * 成功后核心层清空原文档开始新一轮。导出进行中忽略重复调用。
     */
    fun exportMissedDocument(uri: Uri) {
        if (_missedExporting.value) return
        viewModelScope.launch {
            _missedExporting.value = true
            val result = try {
                withContext(Dispatchers.IO) { runCatching { repository.exportMissedDocument(uri) } }
            } finally {
                _missedExporting.value = false
            }
            result.onSuccess { count ->
                when {
                    count > 0 -> _messages.trySend("已导出 $count 条训练记录，原文档已清空")
                    count == 0 -> _messages.trySend("没有可导出的训练记录")
                    else -> _messages.trySend("导出失败，文档保留（写入未完成），请重试")
                }
            }.onFailure { error ->
                _messages.trySend("导出失败，文档保留：${error.message?.takeIf { it.isNotBlank() } ?: "未知错误"}")
            }
        }
    }

    // ---------------------------------------------------------------------
    // 一键反馈（仅上传已标记的漏拦 / 误拦 / 准确消息）
    // ---------------------------------------------------------------------

    /** 清空最近一次一键反馈失败原因（关闭弹窗 / 重新打开弹窗时调用）。 */
    fun clearMissedUploadError() {
        _missedUploadError.value = null
    }

    /**
     * 一键反馈：仅上传本机待导出文档里“已标记”的消息（漏拦 / 误拦 / 准确三类；
     * 未标记的消息不在文档中，不会上传）。
     * 必须先由用户在二次确认弹窗中点击确认才会调用；成功后由核心层 clearMissedDocument
     * 清空文档、标记与反馈标签（ViewModel 不重复清理），失败一律保留。
     */
    fun uploadMissedDocument(uploader: String) {
        if (_missedUploading.value) return
        viewModelScope.launch {
            if (repository.missedDocument.value.count <= 0) {
                _messages.trySend("没有已标记的记录可上传，请先在「记录」页标记漏拦、误拦或准确")
                return@launch
            }
            _missedUploading.value = true
            _missedUploadError.value = null
            try {
                val document = withContext(Dispatchers.IO) {
                    runCatching { repository.missedDocumentJsonl() }
                }.getOrElse { error ->
                    val msg = "读取待上传文档失败：${error.message?.takeIf { it.isNotBlank() } ?: "未知错误"}"
                    _missedUploadError.value = msg
                    _messages.trySend(msg)
                    return@launch
                }
                if (document.isBlank()) {
                    val msg = "没有可上传的已标记记录"
                    _missedUploadError.value = msg
                    _messages.trySend(msg)
                    return@launch
                }
                val endpoint = runCatching { updateManager.resolveFeedbackEndpoint() }
                    .getOrElse { error ->
                        val msg = "解析反馈上传地址失败：${error.message?.takeIf { it.isNotBlank() } ?: "未知错误"}"
                        _missedUploadError.value = msg
                        _messages.trySend(msg)
                        return@launch
                    }
                if (endpoint.isBlank()) {
                    val msg = "反馈上传地址未配置，暂时不能上传；已标记的记录仍保留在本机"
                    _missedUploadError.value = msg
                    _messages.trySend(msg)
                    return@launch
                }
                val modelVersion = classifier.modelInfo.value?.version.orEmpty()
                val result = runCatching {
                    FeedbackUploader.upload(
                        endpoint = endpoint,
                        documentJsonl = document,
                        uploader = uploader,
                        clientVersion = BuildConfig.VERSION_NAME,
                        modelVersion = modelVersion,
                    )
                }.getOrElse { error ->
                    FeedbackUploadResult(
                        ok = false,
                        message = "上传失败：${error.message?.takeIf { it.isNotBlank() } ?: "未知错误"}；待上传记录已保留",
                    )
                }
                if (result.ok) {
                    val uploadedCount = repository.missedDocument.value.count
                    val cleared = withContext(Dispatchers.IO) {
                        runCatching { repository.clearMissedDocument() }.getOrElse { false }
                    }
                    val count = if (result.accepted > 0) result.accepted else uploadedCount
                    if (cleared) {
                        _missedUploadError.value = null
                        _messages.trySend("已上传 $count 条，原文档已清空")
                    } else {
                        val msg = "已上传 $count 条，但清空本机原文档失败；请稍后重试或手动导出"
                        _missedUploadError.value = msg
                        _messages.trySend(msg)
                    }
                } else {
                    val msg = result.message.ifBlank { "上传失败，已标记的记录仍保留在本机，可稍后重试" }
                    _missedUploadError.value = msg
                    _messages.trySend(msg)
                }
            } finally {
                _missedUploading.value = false
            }
        }
    }

    // ---------------------------------------------------------------------
    // 自动更新（客户端 APK + 离线模型）
    // ---------------------------------------------------------------------

    /** 同时检查客户端与模型清单；UpdateManager 内部单飞，重复点击不会重复发起。 */
    fun checkForUpdates() {
        runCatching { updateManager.checkAll() }
            .onFailure { _messages.trySend("检查更新失败：${it.message?.takeIf { m -> m.isNotBlank() } ?: "未知错误"}") }
    }

    /** 下载客户端 APK（校验通过后发“更新就绪”通知，不会自动安装）。 */
    fun downloadClientUpdate() {
        runCatching { updateManager.downloadClientUpdate() }
            .onFailure { _messages.trySend("下载更新失败：${it.message?.takeIf { m -> m.isNotBlank() } ?: "未知错误"}") }
    }

    /** 下载并应用离线模型更新；校验失败时 UpdateManager 保留/回滚旧模型。 */
    fun updateModel() {
        runCatching { updateManager.updateModel() }
            .onFailure { _messages.trySend("更新模型失败：${it.message?.takeIf { m -> m.isNotBlank() } ?: "未知错误"}") }
    }

    /**
     * 校验已下载的客户端更新并拉起系统安装器。
     *
     * @return true 表示已拉起系统安装器；false 表示没有可安装的更新 / 校验失败 / 发起失败，
     *         或已拉起“安装未知应用”授权页需要用户授权后返回再试。具体原因由 UpdateManager
     *         写入 [UpdateUiState.message] / [UpdateUiState.clientError]。
     */
    fun installClientUpdate(): Boolean {
        ExternalFlowGuard.begin()
        val launched = runCatching { updateManager.installClientUpdate() }
            .getOrElse { error ->
                ExternalFlowGuard.end()
                _messages.trySend("发起安装失败：${error.message?.takeIf { m -> m.isNotBlank() } ?: "未知错误"}")
                return false
            }
        // 返回 false 时区分两种情形：已拉起“安装未知应用”授权页则保留 ExternalFlowGuard 直到用户返回；
        // 没有可安装的更新 / 校验失败 / 安装器拉起失败则立即释放。判定规则见 shouldKeepExternalFlowGuard。
        if (!shouldKeepExternalFlowGuard(launched, updateManager.state.value)) ExternalFlowGuard.end()
        return launched
    }

    // ---------------------------------------------------------------------
    // 实验室
    // ---------------------------------------------------------------------

    fun onLabInputChange(text: String) {
        _labState.update { it.copy(input = text, error = null) }
    }

    fun classifyLab() {
        val state = _labState.value
        if (state.loading) return
        val text = state.input.trim()
        if (text.isEmpty()) {
            _labState.update { it.copy(error = "请先输入或选择一条示例文本") }
            return
        }
        _labState.update { it.copy(loading = true, error = null) }
        viewModelScope.launch {
            runCatching { repository.classifyForTest(text) }
                .onSuccess { result ->
                    _labState.update { it.copy(loading = false, result = result) }
                }
                .onFailure { error ->
                    _labState.update {
                        it.copy(
                            loading = false,
                            error = error.message?.takeIf { msg -> msg.isNotBlank() } ?: "离线判断失败，请稍后重试",
                        )
                    }
                }
        }
    }

    // ---------------------------------------------------------------------
    // 设置
    // ---------------------------------------------------------------------

    /** 阈值 0.50–0.95，按 0.01 取整后写回 settings。 */
    fun setThreshold(value: Float) {
        val rounded = ((value * 100f).roundToInt() / 100f).coerceIn(MIN_THRESHOLD, MAX_THRESHOLD)
        repository.updateSettings { it.copy(threshold = rounded) }
    }

    fun resetThreshold() {
        repository.updateSettings { it.copy(threshold = DEFAULT_THRESHOLD) }
    }

    /**
     * 监控范围：全部应用 ↔ 仅选定应用。
     * 首次切换到「仅选定应用」且尚未选择任何应用时，默认把已加载的启动器应用全部选中，
     * 避免保护范围在用户无感知的情况下变成空集；用户可再逐个取消勾选。
     */
    fun setMonitorAll(enabled: Boolean) {
        val apps = _installedApps.value
        repository.updateSettings { current ->
            when {
                enabled -> current.copy(monitorAllApps = true)
                current.monitoredPackages.isNotEmpty() -> current.copy(monitorAllApps = false)
                apps.isNotEmpty() -> current.copy(
                    monitorAllApps = false,
                    monitoredPackages = apps.map { it.packageName }.toSet(),
                )
                else -> current.copy(monitorAllApps = false)
            }
        }
        if (!enabled && apps.isEmpty()) reloadInstalledApps()
    }

    fun setMonitoredApp(packageName: String, monitored: Boolean) {
        repository.updateSettings { current ->
            val next = if (monitored) current.monitoredPackages + packageName
            else current.monitoredPackages - packageName
            current.copy(monitoredPackages = next)
        }
    }

    fun setWhitelistedApp(packageName: String, whitelisted: Boolean) {
        repository.setPackageWhitelisted(packageName, whitelisted)
    }

    /** 0 跟随系统 · 1 浅色 · 2 深色 */
    fun setDarkMode(mode: Int) {
        repository.updateSettings { it.copy(darkMode = mode.coerceIn(0, 2)) }
    }

    /**
     * 导出反馈 JSONL：空数据给出提示；否则通过 ACTION_SEND 分享（share=true）
     * 或写入剪贴板（share=false）。
     */
    fun exportFeedback(share: Boolean) {
        viewModelScope.launch {
            val jsonl = withContext(Dispatchers.IO) {
                runCatching { repository.exportFeedbackJsonl() }.getOrElse { "" }
            }
            val lines = jsonl.lineSequence().map { it.trim() }.filter { it.isNotEmpty() }.toList()
            if (lines.isEmpty()) {
                _messages.trySend("暂无可导出的反馈数据，请先在「记录」中把拦截记录标记为准确或误拦")
                return@launch
            }
            val payload = lines.joinToString("\n")
            if (share) {
                _shareRequests.trySend(ShareRequest(jsonl = payload, count = lines.size))
            } else {
                val context = getApplication<Application>()
                val clipboard = context.getSystemService(ClipboardManager::class.java)
                if (clipboard == null) {
                    _messages.trySend("当前设备无法访问剪贴板")
                } else {
                    runCatching {
                        clipboard.setPrimaryClip(ClipData.newPlainText("ADeona 反馈 JSONL", payload))
                    }.onSuccess {
                        _messages.trySend("已复制 ${lines.size} 条反馈 JSONL 到剪贴板")
                    }.onFailure {
                        _messages.trySend("复制到剪贴板失败：${it.message ?: "未知错误"}")
                    }
                }
            }
        }
    }

    // ---------------------------------------------------------------------
    // 已安装应用（带启动器入口，排除自身）
    // ---------------------------------------------------------------------

    fun reloadInstalledApps() {
        if (_appsLoading.value) return
        viewModelScope.launch {
            _appsLoading.value = true
            val apps = withContext(Dispatchers.IO) {
                runCatching { queryLauncherApps() }.getOrElse { emptyList() }
            }
            _installedApps.value = apps
            _appsLoading.value = false
        }
    }

    private fun queryLauncherApps(): List<InstalledApp> {
        val app = getApplication<Application>()
        val packageManager = app.packageManager
        val launcherIntent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val resolveInfos = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            packageManager.queryIntentActivities(launcherIntent, PackageManager.ResolveInfoFlags.of(0L))
        } else {
            @Suppress("DEPRECATION")
            packageManager.queryIntentActivities(launcherIntent, 0)
        }
        val selfPackage = app.packageName
        val collator = Collator.getInstance(Locale.CHINA)
        return resolveInfos.asSequence()
            .mapNotNull { info ->
                val pkg = info.activityInfo?.packageName ?: return@mapNotNull null
                if (pkg == selfPackage) return@mapNotNull null
                val label = runCatching { info.loadLabel(packageManager)?.toString()?.trim().orEmpty() }
                    .getOrElse { "" }
                    .ifBlank { pkg }
                InstalledApp(packageName = pkg, label = label)
            }
            .distinctBy { it.packageName }
            .sortedWith { a, b -> collator.compare(a.label, b.label) }
            .toList()
    }

    companion object {
        const val SHIZUKU_REQUEST_CODE = 1001
        const val SHIZUKU_PACKAGE = "moe.shizuku.privileged.api"
        const val MIN_THRESHOLD = 0.50f
        const val MAX_THRESHOLD = 0.95f
        const val DEFAULT_THRESHOLD = 0.75f

        private const val STEP_POST_NOTIFICATIONS = "通知权限"
        private const val STEP_NOTIFICATION_APPOP = "通知总开关"
        private const val STEP_LISTENER = "通知使用权"
        private const val STEP_APPOP = "敏感通知权限"
        private const val STEP_BATTERY = "电池白名单"
    }
}
