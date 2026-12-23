package com.adeona.app.core.update

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.FileProvider
import com.adeona.app.BuildConfig
import com.adeona.app.MainActivity
import com.adeona.app.R
import com.adeona.app.core.ai.AiTextClassifier
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

/**
 * 自动更新管理器：客户端 APK 与 AI 模型分离检查/下载/校验/安装。
 *
 * - [state] 为唯一状态源（StateFlow，任意线程可读）；
 * - 每个操作单飞（AtomicBoolean CAS），异步执行在 IO 线程，互不阻塞；
 * - 所有网络/IO 异常转为中文 [UpdateUiState] 字段，不向调用方崩溃；
 * - 模型覆盖写入 `filesDir/ai/`，写前备份、`classifier.reload()` 后校验 ready 与 version，
 *   不一致立即回滚并再次 reload；旧版（assets）始终是回退；
 * - 自动检查严格 12 小时一次（prefs 记录 lastAutoCheckAt）：自动下载模型、自动下载 APK
 *   并通知，不自动安装，不自动上传任何用户数据。
 */
class UpdateManager(
    context: Context,
    private val classifier: AiTextClassifier,
    scope: CoroutineScope? = null
) {

    private val appContext: Context = context.applicationContext ?: context
    private val ownScope: Boolean = scope == null
    private val workScope: CoroutineScope = scope ?: CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val _state = MutableStateFlow(UpdateUiState(modelVersion = currentModelVersion()))
    val state: StateFlow<UpdateUiState> = _state.asStateFlow()

    private val clientCheckBusy = AtomicBoolean(false)
    private val modelCheckBusy = AtomicBoolean(false)
    private val clientDownloadBusy = AtomicBoolean(false)
    private val modelUpdateBusy = AtomicBoolean(false)
    private val autoCheckBusy = AtomicBoolean(false)
    private val activeChecks = AtomicInteger(0)

    /** 同一类更新操作串行化：检查与下载/应用不会互相把状态改回 AVAILABLE/CHECKING。 */
    private val clientOpMutex = Mutex()
    private val modelOpMutex = Mutex()

    @Volatile
    private var modelManifest: ModelManifest? = null

    @Volatile
    private var cachedFeedbackEndpoint: String? = null

    init {
        try {
            val persisted = prefs().getString(KEY_FEEDBACK_ENDPOINT, null)
            if (!persisted.isNullOrBlank() && UpdateParsers.isHttpsUrl(persisted)) cachedFeedbackEndpoint = persisted
        } catch (_: Throwable) {
        }
        try {
            modelManifest = loadPersistedModelManifest()
        } catch (_: Throwable) {
        }
        try {
            workScope.launch(Dispatchers.IO) {
                try {
                    classifier.modelInfo.collect { info -> syncModelVersion(info?.version) }
                } catch (t: Throwable) {
                    if (t is CancellationException) throw t
                }
            }
        } catch (_: Throwable) {
        }
    }

    // ------------------------------------------------------------------ public API

    /** 同时检查客户端与模型清单（各自单飞、互不阻塞）。 */
    fun checkAll() {
        checkClient()
        checkModel()
    }

    /** 检查客户端 APK 更新（client.json）。 */
    fun checkClient() {
        launchOp(clientCheckBusy) { doCheckClient() }
    }

    /** 检查模型更新（model.json）。 */
    fun checkModel() {
        launchOp(modelCheckBusy) { doCheckModel() }
    }

    /** 下载客户端更新到 filesDir/updates/pending.apk，校验后发更新就绪通知。 */
    fun downloadClientUpdate() {
        launchOp(clientDownloadBusy) { doDownloadClient() }
    }

    /**
     * 校验 pending.apk 并拉起系统安装器。
     * 无“安装未知应用”权限时打开系统授权页并返回 false；成功拉起安装器返回 true。
     */
    fun installClientUpdate(): Boolean {
        if (clientDownloadBusy.get()) {
            _state.update { it.copy(message = "新版本正在下载，请下载完成后再安装") }
            return false
        }
        try {
            val apk = pendingApk()
            val meta = _state.value.client ?: readPendingManifest()
            val expectedSha = meta?.sha256
            if (!apk.isFile || expectedSha.isNullOrBlank()) {
                val msg = "没有可安装的更新，请先检查并下载新版本"
                _state.update { it.copy(clientPhase = UpdatePhase.FAILED, clientError = msg) }
                return false
            }
            if (!UpdateHash.isFileVerified(apk, expectedSha, meta.sizeBytes)) {
                runCatching { apk.delete() }
                val msg = "安装包校验失败，请重新下载"
                _state.update { it.copy(clientPhase = UpdatePhase.FAILED, clientError = msg) }
                return false
            }
            if (!appContext.packageManager.canRequestPackageInstalls()) {
                val msg = "请先允许 ADeona 安装未知来源应用，返回后再点一次安装"
                _state.update { it.copy(message = msg) }
                try {
                    val intent = Intent(
                        Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:${appContext.packageName}")
                    ).apply { addFlags(Intent.FLAG_ACTIVITY_NEW_TASK) }
                    appContext.startActivity(intent)
                } catch (t: Throwable) {
                    Log.w(TAG, "打开未知来源应用授权页失败: ${t.message}")
                    val fallback = "请在系统设置中允许 ADeona 安装未知应用后重试"
                    _state.update { it.copy(message = fallback, clientError = fallback) }
                }
                return false
            }
            val uri = FileProvider.getUriForFile(appContext, "${appContext.packageName}.files", apk)
            val installIntent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, APK_MIME)
                // 0x08000000 = 多任务标志：避免复用上次残留的 PackageInstaller 任务（其栈顶停在
                // InstallSuccess/DeleteStagedFileOnResult 时，新安装会被直接吞掉）。
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK or 0x08000000)
            }
            appContext.startActivity(installIntent)
            _state.update {
                it.copy(clientPhase = UpdatePhase.INSTALLING, clientError = null, message = "已打开系统安装器")
            }
            return true
        } catch (t: Throwable) {
            val msg = "无法打开系统安装器：" + (t.message?.take(120) ?: t.javaClass.simpleName)
            _state.update { it.copy(clientPhase = UpdatePhase.FAILED, clientError = msg) }
            Log.w(TAG, "安装更新失败: ${t.javaClass.simpleName}: ${t.message}")
            return false
        }
    }

    /** 下载并应用模型更新（model.json）；任何校验失败都保留/回滚旧模型。 */
    fun updateModel() {
        launchOp(modelUpdateBusy) { doUpdateModel() }
    }

    /**
     * 自动检查（12 小时一次，prefs 记录 lastAutoCheckAt）：启动时与 GuardService 定时调用。
     * 自动下载模型；客户端自动下载后在下载完成时发通知，但不自动安装；绝不上传用户数据。
     */
    fun autoCheckIfDue() {
        if (!autoCheckBusy.compareAndSet(false, true)) return
        try {
            workScope.launch(Dispatchers.IO) {
                try {
                    val now = System.currentTimeMillis()
                    val last = prefs().getLong(KEY_LAST_AUTO_CHECK, 0L)
                    if (last > 0L && now >= last && now - last < UpdateLimits.AUTO_CHECK_INTERVAL_MS) return@launch
                    prefs().edit().putLong(KEY_LAST_AUTO_CHECK, now).apply()
                    doAutoCheck()
                } catch (t: Throwable) {
                    if (t is CancellationException) throw t
                    Log.w(TAG, "自动检查更新异常: ${t.javaClass.simpleName}: ${t.message}")
                } finally {
                    autoCheckBusy.set(false)
                }
            }
        } catch (t: Throwable) {
            autoCheckBusy.set(false)
            Log.w(TAG, "无法启动自动检查更新: ${t.message}")
        }
    }

    /** 同步缓存版反馈地址（已从 config.json 解析到的地址优先，否则回退 BuildConfig，可能为空串）。 */
    fun feedbackEndpoint(): String {
        val cached = cachedFeedbackEndpoint
        if (!cached.isNullOrBlank()) return cached
        return BuildConfig.FEEDBACK_ENDPOINT.trim()
    }

    /**
     * 解析反馈上传地址：优先缓存，其次拉取 UPDATE_BASE_URL/config.json 的 feedbackEndpoint，
     * 失败回退 BuildConfig.FEEDBACK_ENDPOINT（可能为空串）。
     */
    suspend fun resolveFeedbackEndpoint(): String {
        val cached = cachedFeedbackEndpoint
        if (!cached.isNullOrBlank()) return cached
        val fetched = withContext(Dispatchers.IO) {
            var endpoint: String? = null
            for (base in manifestBases()) {
                try {
                    val json = HttpDownloader.fetchText(
                        base + CONFIG_FILE,
                        connectTimeoutMs = UpdateLimits.MANIFEST_CONNECT_TIMEOUT_MS,
                        readTimeoutMs = UpdateLimits.MANIFEST_READ_TIMEOUT_MS
                    )
                    val candidate = UpdateParsers.parseConfigEndpoint(json)
                    if (!candidate.isNullOrBlank()) {
                        endpoint = candidate
                        break
                    }
                } catch (t: Throwable) {
                    if (t is CancellationException) throw t
                    Log.w(TAG, "读取反馈配置失败(${base.take(48)}): ${t.javaClass.simpleName}: ${t.message}")
                }
            }
            endpoint
        }
        if (!fetched.isNullOrBlank()) {
            cachedFeedbackEndpoint = fetched
            try {
                prefs().edit().putString(KEY_FEEDBACK_ENDPOINT, fetched).apply()
            } catch (_: Throwable) {
            }
            return fetched
        }
        return BuildConfig.FEEDBACK_ENDPOINT.trim()
    }

    /** 仅当本类自建了协程作用域时取消其任务；外部传入的 scope 由调用方负责取消。 */
    fun close() {
        if (ownScope) {
            try {
                workScope.cancel()
            } catch (_: Throwable) {
            }
        }
    }

    // ------------------------------------------------------------------ internal ops

    private fun launchOp(busy: AtomicBoolean, block: suspend () -> Unit) {
        if (!busy.compareAndSet(false, true)) return
        try {
            workScope.launch(Dispatchers.IO) {
                try {
                    block()
                } catch (t: Throwable) {
                    if (t is CancellationException) throw t
                    Log.w(TAG, "更新任务异常: ${t.javaClass.simpleName}: ${t.message}")
                } finally {
                    busy.set(false)
                }
            }
        } catch (t: Throwable) {
            busy.set(false)
            Log.w(TAG, "无法启动更新任务: ${t.message}")
        }
    }

    private suspend fun runOp(busy: AtomicBoolean, block: suspend () -> Unit) {
        if (!busy.compareAndSet(false, true)) return
        try {
            block()
        } catch (t: Throwable) {
            if (t is CancellationException) throw t
            Log.w(TAG, "更新任务异常: ${t.javaClass.simpleName}: ${t.message}")
        } finally {
            busy.set(false)
        }
    }

    private fun beginCheck() {
        activeChecks.incrementAndGet()
        _state.update { it.copy(checking = true) }
    }

    private fun endCheck() {
        val remaining = activeChecks.decrementAndGet().coerceAtLeast(0)
        _state.update { it.copy(checking = remaining > 0, lastCheckedAt = System.currentTimeMillis()) }
    }

    private suspend fun doCheckClient() = clientOpMutex.withLock { doCheckClientLocked() }

    private suspend fun doCheckClientLocked() {
        // 下载/安装进行中时跳过本轮检查，避免把阶段改回 CHECKING/AVAILABLE 造成重复更新提示。
        if (clientDownloadBusy.get() || _state.value.clientPhase == UpdatePhase.DOWNLOADING ||
            _state.value.clientPhase == UpdatePhase.INSTALLING
        ) return
        beginCheck()
        _state.update { it.copy(clientPhase = UpdatePhase.CHECKING, clientError = null) }
        try {
            val remote = withContext(Dispatchers.IO) { fetchClientManifest() }
            val isNewer = remote.versionCode > BuildConfig.VERSION_CODE
            if (isNewer) {
                val phase = withContext(Dispatchers.IO) {
                    phaseForAvailable(remote)
                }
                _state.update {
                    it.copy(client = remote, clientPhase = phase, clientProgress = 0, clientError = null)
                }
            } else {
                _state.update {
                    it.copy(client = remote, clientPhase = UpdatePhase.UP_TO_DATE, clientProgress = 0, clientError = null)
                }
            }
        } catch (t: Throwable) {
            if (t is CancellationException) throw t
            val msg = HttpDownloader.userMessage(t)
            _state.update { it.copy(clientPhase = UpdatePhase.FAILED, clientError = msg) }
            Log.w(TAG, "检查客户端更新失败: ${t.javaClass.simpleName}: ${t.message}")
        } finally {
            endCheck()
        }
    }

    private fun phaseForAvailable(remote: ClientUpdate): UpdatePhase {
        val apk = pendingApk()
        return if (apk.isFile && UpdateHash.isFileVerified(apk, remote.sha256, remote.sizeBytes)) {
            UpdatePhase.READY_TO_INSTALL
        } else {
            UpdatePhase.AVAILABLE
        }
    }

    private suspend fun doCheckModel() = modelOpMutex.withLock { doCheckModelLocked() }

    private suspend fun doCheckModelLocked() {
        // 下载/应用进行中时跳过检查，避免重复下载或覆盖进度。
        if (modelUpdateBusy.get() || _state.value.modelPhase == UpdatePhase.DOWNLOADING ||
            _state.value.modelPhase == UpdatePhase.APPLYING
        ) return
        beginCheck()
        _state.update { it.copy(modelPhase = UpdatePhase.CHECKING, modelError = null) }
        try {
            val (manifest, json) = withContext(Dispatchers.IO) { fetchModelManifest() }
            withContext(Dispatchers.IO) { persistModelManifest(json) }
            modelManifest = manifest
            var current = _state.value.modelVersion ?: currentModelVersion()
            if (current == null) {
                runCatching { classifier.initialize() }
                current = currentModelVersion()
            }
            val newer = current == null || VersionCompare.isNewer(manifest.version, current)
            _state.update {
                it.copy(
                    latestModelVersion = manifest.version,
                    modelPhase = if (newer) UpdatePhase.AVAILABLE else UpdatePhase.UP_TO_DATE,
                    modelError = null
                )
            }
        } catch (t: Throwable) {
            if (t is CancellationException) throw t
            val msg = HttpDownloader.userMessage(t)
            _state.update { it.copy(modelPhase = UpdatePhase.FAILED, modelError = msg) }
            Log.w(TAG, "检查模型更新失败: ${t.javaClass.simpleName}: ${t.message}")
        } finally {
            endCheck()
        }
    }

    private suspend fun doDownloadClient() = clientOpMutex.withLock { doDownloadClientLocked() }

    private suspend fun doDownloadClientLocked() {
        if (_state.value.clientPhase == UpdatePhase.INSTALLING) return
        val remote = _state.value.client
        if (remote == null) {
            val msg = "尚未检查到可用的客户端更新，请先检查更新"
            _state.update { it.copy(clientPhase = UpdatePhase.FAILED, clientError = msg) }
            return
        }
        if (remote.versionCode <= BuildConfig.VERSION_CODE) {
            _state.update { it.copy(clientPhase = UpdatePhase.UP_TO_DATE, clientProgress = 0, clientError = null) }
            return
        }
        val dest = pendingApk()
        if (dest.isFile && UpdateHash.isFileVerified(dest, remote.sha256, remote.sizeBytes)) {
            // 已下载且校验通过：直接复用，不重复下载也不重复发送通知。
            if (_state.value.clientPhase != UpdatePhase.READY_TO_INSTALL) {
                _state.update {
                    it.copy(
                        clientPhase = UpdatePhase.READY_TO_INSTALL,
                        clientProgress = 100,
                        clientError = null,
                        message = "新版本 ${remote.versionName} 已下载，校验通过"
                    )
                }
            }
            return
        }
        _state.update {
            it.copy(
                clientPhase = UpdatePhase.DOWNLOADING,
                clientProgress = 0,
                clientError = null,
                message = "正在下载新版本 ${remote.versionName}…"
            )
        }
        val tmp = File(updatesDir(), "pending.apk.tmp")
        try {
            withContext(Dispatchers.IO) {
                val dir = updatesDir()
                if (!dir.exists() && !dir.mkdirs()) throw UpdateException("无法创建更新目录")
                val totalForProgress = if (remote.sizeBytes > 0) remote.sizeBytes else UpdateLimits.MAX_APK_BYTES
                var lastPercent = -1
                downloadVerified(
                    urls = remote.downloadUrls,
                    tmp = tmp,
                    expectedSha = remote.sha256,
                    expectedSize = remote.sizeBytes,
                    maxBytes = UpdateLimits.MAX_APK_BYTES
                ) { downloaded, _ ->
                    val pct = ((downloaded * 100) / totalForProgress.coerceAtLeast(1)).coerceIn(0, 100).toInt()
                    if (pct != lastPercent) {
                        lastPercent = pct
                        _state.update { it.copy(clientProgress = pct) }
                    }
                }
                if (dest.exists() && !dest.delete()) throw UpdateException("无法替换旧的待安装文件")
                if (!tmp.renameTo(dest)) {
                    try {
                        Files.move(tmp.toPath(), dest.toPath(), StandardCopyOption.REPLACE_EXISTING)
                    } catch (e: Throwable) {
                        throw UpdateException("保存安装包失败")
                    }
                }
                writePendingManifest(remote)
            }
            _state.update {
                it.copy(
                    clientPhase = UpdatePhase.READY_TO_INSTALL,
                    clientProgress = 100,
                    clientError = null,
                    message = "新版本 ${remote.versionName} 已下载，校验通过"
                )
            }
            try {
                notifyUpdateReady(remote)
            } catch (t: Throwable) {
                Log.w(TAG, "更新就绪通知发送失败: ${t.message}")
            }
        } catch (t: Throwable) {
            if (t is CancellationException) throw t
            withContext(Dispatchers.IO) { runCatching { tmp.delete() } }
            val msg = HttpDownloader.userMessage(t)
            _state.update { it.copy(clientPhase = UpdatePhase.FAILED, clientError = msg, message = null) }
            Log.w(TAG, "下载客户端更新失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    private suspend fun doUpdateModel() = modelOpMutex.withLock { doUpdateModelLocked() }

    private suspend fun doUpdateModelLocked() {
        if (_state.value.modelPhase == UpdatePhase.APPLYING) return
        _state.update {
            it.copy(modelPhase = UpdatePhase.DOWNLOADING, modelProgress = 0, modelError = null, message = "正在准备模型更新…")
        }
        val tmp = File(updatesDir(), "model_tmp")
        val backupDir = File(updatesDir(), "model_backup")
        try {
            val manifest = modelManifest ?: withContext(Dispatchers.IO) {
                val (fetched, text) = fetchModelManifest()
                persistModelManifest(text)
                fetched
            }.also { modelManifest = it }

            var current = _state.value.modelVersion ?: currentModelVersion()
            if (current == null) {
                runCatching { classifier.initialize() }
                current = currentModelVersion()
            }
            if (current != null && !VersionCompare.isNewer(manifest.version, current)) {
                _state.update {
                    it.copy(
                        latestModelVersion = manifest.version,
                        modelPhase = UpdatePhase.UP_TO_DATE,
                        modelProgress = 0,
                        modelError = null,
                        message = "模型已是最新版本（${manifest.version}）"
                    )
                }
                return
            }

            withContext(Dispatchers.IO) {
                if (tmp.exists()) tmp.deleteRecursively()
                if (!tmp.mkdirs()) throw UpdateException("无法创建模型临时目录")
                val total = manifest.files.sumOf { it.sizeBytes }
                var doneBefore = 0L
                for (file in manifest.files) {
                    val dest = File(tmp, file.name)
                    var lastPercent = -1
                    downloadVerified(
                        urls = file.downloadUrls,
                        tmp = dest,
                        expectedSha = file.sha256,
                        expectedSize = file.sizeBytes,
                        maxBytes = file.sizeBytes
                    ) { downloaded, _ ->
                        val overall = doneBefore + downloaded
                        val pct = ((overall * 100) / total.coerceAtLeast(1)).coerceIn(0, 100).toInt()
                        if (pct != lastPercent) {
                            lastPercent = pct
                            _state.update { it.copy(modelProgress = pct) }
                        }
                    }
                    doneBefore += file.sizeBytes
                }
                val metaJson = File(tmp, ModelFileNames.META).readText(Charsets.UTF_8)
                val meta = UpdateParsers.parseModelMeta(metaJson)
                val inconsistency = UpdateParsers.checkModelMetaConsistency(manifest, meta)
                if (inconsistency != null) throw UpdateException(inconsistency)
            }

            _state.update { it.copy(modelPhase = UpdatePhase.APPLYING, modelProgress = 100) }
            val applyError = withContext(Dispatchers.IO) {
                applyModelFiles(tmp, aiDir(), backupDir, manifest.version)
            }
            if (applyError != null) {
                withContext(Dispatchers.IO) {
                    runCatching { tmp.deleteRecursively() }
                    runCatching { backupDir.deleteRecursively() }
                }
                _state.update { it.copy(modelPhase = UpdatePhase.FAILED, modelError = applyError, message = null) }
                Log.w(TAG, "应用模型更新失败: $applyError")
                return
            }
            val loadedVersion = currentModelVersion()
            _state.update {
                it.copy(
                    modelVersion = loadedVersion ?: it.modelVersion,
                    latestModelVersion = manifest.version,
                    modelPhase = UpdatePhase.UP_TO_DATE,
                    modelProgress = 100,
                    modelError = null,
                    message = "模型已更新到 ${manifest.version}"
                )
            }
        } catch (t: Throwable) {
            if (t is CancellationException) throw t
            withContext(Dispatchers.IO) {
                runCatching { tmp.deleteRecursively() }
            }
            val msg = HttpDownloader.userMessage(t)
            _state.update { it.copy(modelPhase = UpdatePhase.FAILED, modelError = msg, message = null) }
            Log.w(TAG, "模型更新失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    /**
     * 把临时目录的三件套写入 filesDir/ai 并 reload classifier；返回 null 表示成功，否则返回中文错误
     * （此方法内部已完成回滚与再次 reload，旧模型/ assets 回退始终可用）。
     */
    private fun applyModelFiles(tmp: File, aiDir: File, backupDir: File, expectedVersion: String): String? {
        val backedUp = ArrayList<String>()
        try {
            if (backupDir.exists()) backupDir.deleteRecursively()
            if (!backupDir.mkdirs()) throw UpdateException("无法创建模型备份目录")
            val existingNames = if (aiDir.isDirectory) (aiDir.list()?.toList() ?: emptyList()) else emptyList()
            val existing = ModelApplyCheck.existingOverrides(existingNames)
            for (name in existing) {
                File(aiDir, name).copyTo(File(backupDir, name), overwrite = true)
                backedUp.add(name)
            }
            if (!aiDir.isDirectory && !aiDir.mkdirs()) throw UpdateException("无法创建模型目录")
            for (name in ModelFileNames.REQUIRED) {
                val src = File(tmp, name)
                val stage = File(aiDir, "$name.part")
                src.copyTo(stage, overwrite = true)
                val target = File(aiDir, name)
                if (!stage.renameTo(target)) {
                    try {
                        Files.move(stage.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
                    } catch (e: Throwable) {
                        throw UpdateException("写入模型文件失败：$name")
                    }
                }
            }
            classifier.reload()
            val info = classifier.modelInfo.value
            if (ModelApplyCheck.shouldRollbackAfterReload(info?.ready == true, info?.version, expectedVersion)) {
                rollbackModelFiles(aiDir, backupDir, backedUp)
                classifier.reload()
                syncModelVersion(currentModelVersion())
                return "新模型加载校验未通过，已回滚到原模型"
            }
            runCatching { backupDir.deleteRecursively() }
            runCatching { tmp.deleteRecursively() }
            return null
        } catch (t: Throwable) {
            try {
                rollbackModelFiles(aiDir, backupDir, backedUp)
            } catch (e: Throwable) {
                Log.w(TAG, "回滚模型文件失败: ${e.message}")
            }
            try {
                classifier.reload()
            } catch (_: Throwable) {
            }
            syncModelVersion(currentModelVersion())
            return if (t is UpdateException) t.message ?: "应用模型失败" else "应用模型失败，已回滚到原模型"
        }
    }

    /** 删除本次写入的三件套并恢复备份（无备份时 classifier 回退到 assets）。 */
    private fun rollbackModelFiles(aiDir: File, backupDir: File, backedUp: List<String>) {
        for (name in ModelFileNames.REQUIRED) {
            runCatching { File(aiDir, name).delete() }
            runCatching { File(aiDir, "$name.part").delete() }
        }
        for (name in backedUp) {
            val src = File(backupDir, name)
            if (src.isFile) {
                if (!aiDir.isDirectory) aiDir.mkdirs()
                src.copyTo(File(aiDir, name), overwrite = true)
            }
        }
    }

    private suspend fun doAutoCheck() {
        runOp(clientCheckBusy) { doCheckClient() }
        if (_state.value.clientPhase == UpdatePhase.AVAILABLE) {
            runOp(clientDownloadBusy) { doDownloadClient() }
        }
        runOp(modelCheckBusy) { doCheckModel() }
        if (_state.value.modelPhase == UpdatePhase.AVAILABLE) {
            runOp(modelUpdateBusy) { doUpdateModel() }
        }
    }

    // ------------------------------------------------------------------ notification

    private fun notifyUpdateReady(remote: ClientUpdate) {
        val nm = appContext.getSystemService(NotificationManager::class.java) ?: return
        if (nm.getNotificationChannel(CHANNEL_UPDATES) == null) {
            val channel = NotificationChannel(
                CHANNEL_UPDATES,
                "更新通知",
                NotificationManager.IMPORTANCE_DEFAULT
            ).apply {
                description = "通知 ADeona 新版本已下载就绪"
            }
            nm.createNotificationChannel(channel)
        }
        val intent = Intent(appContext, MainActivity::class.java).apply {
            action = ACTION_INSTALL_UPDATE
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pendingIntent = PendingIntent.getActivity(
            appContext,
            REQUEST_INSTALL_NOTIFICATION,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val notification = NotificationCompat.Builder(appContext, CHANNEL_UPDATES)
            .setSmallIcon(R.drawable.ic_stat_guard)
            .setContentTitle("ADeona 新版本已就绪")
            .setContentText("版本 ${remote.versionName} 已下载并通过校验，点按安装")
            .setStyle(
                NotificationCompat.BigTextStyle()
                    .bigText("版本 ${remote.versionName} 已下载并通过校验。点按打开 ADeona 并安装；在你确认前不会更改已安装的应用。")
            )
            .setContentIntent(pendingIntent)
            .setAutoCancel(true)
            .setOnlyAlertOnce(true)
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setCategory(NotificationCompat.CATEGORY_STATUS)
            .build()
        val compat = NotificationManagerCompat.from(appContext)
        if (!compat.areNotificationsEnabled()) return
        compat.notify(NOTIFICATION_ID_UPDATE, notification)
    }

    // ------------------------------------------------------------------ helpers

    private fun baseUrl(): String = normalizeBase(BuildConfig.UPDATE_BASE_URL)

    private fun normalizeBase(raw: String): String {
        val value = raw.trim()
        if (value.isEmpty()) return value
        return if (value.endsWith("/")) value else "$value/"
    }

    /**
     * 更新清单检查线路：自建 Pages → 国内加速镜像（gh-proxy / ghproxy.net 代理 raw）→
     * GitHub raw → jsDelivr；按顺序自动回退，全部失败才报错。
     */
    private fun manifestBases(): List<String> = listOf(
        baseUrl(),
        GH_PROXY_RAW_BASE,
        GH_PROXY_NET_RAW_BASE,
        GITHUB_RAW_BASE,
        JSDELIVR_BASE
    ).filter { it.isNotBlank() }.map(::normalizeBase).distinct()

    private fun fetchClientManifest(): ClientUpdate {
        for (base in manifestBases()) {
            try {
                val text = HttpDownloader.fetchText(
                    base + CLIENT_FILE,
                    connectTimeoutMs = UpdateLimits.MANIFEST_CONNECT_TIMEOUT_MS,
                    readTimeoutMs = UpdateLimits.MANIFEST_READ_TIMEOUT_MS
                )
                return UpdateParsers.parseClient(text)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Log.w(TAG, "客户端清单线路失败: ${t.javaClass.simpleName}: ${t.message}")
            }
        }
        throw UpdateException("更新检查失败：所有线路均不可用，请检查网络后重试")
    }

    private fun fetchModelManifest(): Pair<ModelManifest, String> {
        for (base in manifestBases()) {
            try {
                val text = HttpDownloader.fetchText(
                    base + MODEL_FILE,
                    connectTimeoutMs = UpdateLimits.MANIFEST_CONNECT_TIMEOUT_MS,
                    readTimeoutMs = UpdateLimits.MANIFEST_READ_TIMEOUT_MS
                )
                return UpdateParsers.parseModel(text) to text
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Log.w(TAG, "模型清单线路失败: ${t.javaClass.simpleName}: ${t.message}")
            }
        }
        throw UpdateException("更新检查失败：所有线路均不可用，请检查网络后重试")
    }

    /**
     * 依次尝试主地址和 mirrors，只有文件大小与 SHA-256 全部通过才成功；
     * 每个线路都先清理临时文件，避免残留的损坏内容被误用。
     */
    private fun downloadVerified(
        urls: List<String>,
        tmp: File,
        expectedSha: String,
        expectedSize: Long,
        maxBytes: Long,
        onProgress: (Long, Long) -> Unit
    ) {
        if (urls.isEmpty()) throw UpdateException("没有可用的下载地址")
        var last: Throwable? = null
        for ((index, url) in urls.withIndex()) {
            try {
                if (tmp.exists()) tmp.delete()
                tmp.parentFile?.mkdirs()
                HttpDownloader.downloadToFile(url, tmp, maxBytes, onProgress)
                if (expectedSize > 0 && tmp.length() != expectedSize) {
                    throw UpdateException("下载文件大小校验失败")
                }
                val actualSha = UpdateHash.sha256Hex(tmp)
                if (!actualSha.equals(expectedSha, ignoreCase = true)) {
                    throw UpdateException("下载文件 SHA-256 校验失败")
                }
                return
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                last = t
                runCatching { tmp.delete() }
                Log.w(TAG, "下载线路失败(${index + 1}/${urls.size}): ${t.javaClass.simpleName}: ${t.message}")
            }
        }
        throw last ?: UpdateException("下载失败：所有线路均不可用")
    }

    private fun prefs() = appContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    private fun updatesDir(): File = File(appContext.filesDir, UPDATES_DIR)

    private fun pendingApk(): File = File(updatesDir(), "pending.apk")

    private fun pendingManifestFile(): File = File(updatesDir(), "pending_client.json")

    private fun aiDir(): File = File(appContext.filesDir, AI_DIR)

    private fun modelManifestFile(): File = File(updatesDir(), "model_manifest.json")

    private fun persistModelManifest(json: String) {
        try {
            val dir = updatesDir()
            if (!dir.exists()) dir.mkdirs()
            modelManifestFile().writeText(json, Charsets.UTF_8)
        } catch (t: Throwable) {
            Log.w(TAG, "保存模型清单缓存失败: ${t.message}")
        }
    }

    private fun loadPersistedModelManifest(): ModelManifest? {
        val f = modelManifestFile()
        if (!f.isFile) return null
        return try {
            UpdateParsers.parseModel(f.readText(Charsets.UTF_8))
        } catch (_: Throwable) {
            null
        }
    }

    private fun writePendingManifest(remote: ClientUpdate) {
        val json = buildString {
            append("{\"versionCode\":").append(remote.versionCode)
            append(",\"versionName\":").append(JsonLite.quote(remote.versionName))
            append(",\"apkUrl\":").append(JsonLite.quote(remote.apkUrl))
            append(",\"sha256\":").append(JsonLite.quote(remote.sha256))
            append(",\"sizeBytes\":").append(remote.sizeBytes)
            append(",\"notes\":").append(JsonLite.quote(remote.notes))
            append(",\"mirrors\":[")
            remote.mirrors.forEachIndexed { index, mirror ->
                if (index > 0) append(',')
                append(JsonLite.quote(mirror))
            }
            append("]}")
        }
        pendingManifestFile().writeText(json, Charsets.UTF_8)
    }

    private fun readPendingManifest(): ClientUpdate? {
        val f = pendingManifestFile()
        if (!f.isFile) return null
        return try {
            UpdateParsers.parseClient(f.readText(Charsets.UTF_8))
        } catch (_: Throwable) {
            null
        }
    }

    private fun currentModelVersion(): String? = try {
        classifier.modelInfo.value?.version
    } catch (_: Throwable) {
        null
    }

    private fun syncModelVersion(version: String?) {
        if (version == null) return
        _state.update { if (it.modelVersion == version) it else it.copy(modelVersion = version) }
    }

    companion object {
        private const val TAG = "UpdateManager"

        /** 更新就绪通知频道（由 UpdateManager 自建）。 */
        const val CHANNEL_UPDATES = "adeona_updates"

        /** 通知点击后打开 MainActivity 的动作；UI 收到后应调用 installClientUpdate()。 */
        const val ACTION_INSTALL_UPDATE = "com.adeona.app.action.INSTALL_UPDATE"

        const val NOTIFICATION_ID_UPDATE = 3001

        private const val REQUEST_INSTALL_NOTIFICATION = 3001
        private const val APK_MIME = "application/vnd.android.package-archive"

        private const val CLIENT_FILE = "client.json"
        private const val MODEL_FILE = "model.json"
        private const val CONFIG_FILE = "config.json"
        private const val GITHUB_RAW_BASE = "https://raw.githubusercontent.com/kaixuanjun/ADeona/main/update/"
        private const val GH_PROXY_RAW_BASE = "https://gh-proxy.com/https://raw.githubusercontent.com/kaixuanjun/ADeona/main/update/"
        private const val GH_PROXY_NET_RAW_BASE = "https://ghproxy.net/https://raw.githubusercontent.com/kaixuanjun/ADeona/main/update/"
        private const val JSDELIVR_BASE = "https://cdn.jsdelivr.net/gh/kaixuanjun/ADeona@main/update/"

        private const val PREFS_NAME = "adeona_update_prefs"
        private const val KEY_LAST_AUTO_CHECK = "last_auto_check_at"
        private const val KEY_FEEDBACK_ENDPOINT = "cached_feedback_endpoint"

        internal const val UPDATES_DIR = "updates"
        internal const val AI_DIR = "ai"
    }
}
