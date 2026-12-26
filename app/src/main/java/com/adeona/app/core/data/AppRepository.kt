package com.adeona.app.core.data

import android.content.ComponentName
import android.content.ContentValues
import android.content.Context
import android.content.SharedPreferences
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import android.net.Uri
import android.os.PowerManager
import android.provider.Settings
import android.util.Log
import androidx.core.app.NotificationManagerCompat
import com.adeona.app.core.AppGraph
import com.adeona.app.core.ai.AiTextClassifier
import com.adeona.app.core.ai.OnnxAdClassifier
import com.adeona.app.core.model.AppSettings
import com.adeona.app.core.model.ClassificationResult
import com.adeona.app.core.model.DashboardState
import com.adeona.app.core.model.FeedbackLabel
import com.adeona.app.core.model.HistoryAction
import com.adeona.app.core.model.HistoryItem
import com.adeona.app.core.model.MissedDocumentState
import com.adeona.app.core.model.ModelInfo
import com.adeona.app.core.model.NotificationEvent
import com.adeona.app.core.model.PassedNotification
import com.adeona.app.core.model.ShizukuStatus
import com.adeona.app.core.model.Stats
import com.adeona.app.core.policy.NotificationPolicy
import com.adeona.app.core.shizuku.ShizukuManager
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.time.LocalDate
import java.util.UUID

/**
 * Repository backing all screens (docs/CONTRACTS.md section 2.4).
 *
 * - Settings: SharedPreferences (`adeona_prefs`), defaults per contract.
 * - History: SQLite (`adeona.db`), rows ordered `timestamp DESC, id DESC`.
 * - Flows: [settings], [history], [stats], [dashboard] as StateFlow.
 * - Thread-safety: synchronized state mutation; DB/IO on Dispatchers.IO; blocking DB calls
 *   are short single-row SQLite operations. [close] cancels the internal scope and closes
 *   the database/coroutine resources.
 * - Extra optional constructor parameters (`classifier`, `shizuku`) exist for tests and are
 *   defaulted from [AppGraph]; the contract constructor `AppRepository(context)` stays valid.
 */
class AppRepository(
    context: Context,
    private val classifier: AiTextClassifier? = null,
    private val shizuku: ShizukuManager? = null
) {

    private val appContext: Context = context.applicationContext ?: context
    private val prefs: SharedPreferences =
        appContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    private val dbHelper = HistoryDbHelper(appContext)

    private val settingsLock = Any()
    private val dbLock = Any()
    private val dashboardLock = Any()
    private val fallbackLock = Any()

    /** 保护统一训练记录文档（文件 + 内存文本 + flow）与 [markMissed]/[submitFeedback]/[exportMissedDocument]/[clearMissedDocument]。 */
    private val missedLock = Any()

    @Volatile
    private var missedDocText: String = ""

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    @Volatile
    private var closed = false

    @Volatile
    private var dbOpened = false

    @Volatile
    private var fallbackClassifier: OnnxAdClassifier? = null

    private val _settings = MutableStateFlow(loadSettings())
    val settings: StateFlow<AppSettings> = _settings.asStateFlow()

    private val _history = MutableStateFlow<List<HistoryItem>>(emptyList())
    val history: StateFlow<List<HistoryItem>> = _history.asStateFlow()

    private val _stats = MutableStateFlow(Stats())
    val stats: StateFlow<Stats> = _stats.asStateFlow()

    /** 最近被 AI 放行（未拦截）的通知，按 timestamp 倒序，最多 [PASSED_LIMIT] 条。 */
    private val _passedNotifications = MutableStateFlow<List<PassedNotification>>(emptyList())
    val passedNotifications: StateFlow<List<PassedNotification>> = _passedNotifications.asStateFlow()

    /** 统一训练记录文档（`filesDir/missed_ads_pending.jsonl`）的条数与两组已标记 id（漏拦 / 反馈）。 */
    private val _missedDocument = MutableStateFlow(MissedDocumentState())
    val missedDocument: StateFlow<MissedDocumentState> = _missedDocument.asStateFlow()

    private val _shizukuStatus = MutableStateFlow(ShizukuStatus())
    private val _listenerConnected = MutableStateFlow(false)
    private val _listenerEnabled = MutableStateFlow(false)
    private val _batteryWhitelisted = MutableStateFlow(false)
    private val _modelInfo = MutableStateFlow<ModelInfo?>(null)

    private val _dashboard = MutableStateFlow(
        DashboardState(
            protectionEnabled = _settings.value.enabled,
            settings = _settings.value
        )
    )
    val dashboard: StateFlow<DashboardState> = _dashboard.asStateFlow()

    init {
        restoreMissedDocument()
        _modelInfo.value = resolveClassifier().modelInfo.value
        try {
            val sz = resolveShizuku()
            if (sz != null) _shizukuStatus.value = sz.status.value
        } catch (_: Throwable) {
        }
        scope.launch {
            try {
                resolveClassifier().modelInfo.collect { info ->
                    if (closed) return@collect
                    _modelInfo.value = info
                    rebuildDashboard()
                }
            } catch (t: Throwable) {
                Log.w(TAG, "模型信息订阅结束: ${t.message}")
            }
        }
        scope.launch {
            try {
                resolveShizuku()?.status?.collect { status ->
                    if (closed) return@collect
                    _shizukuStatus.value = status
                    rebuildDashboard()
                }
            } catch (t: Throwable) {
                Log.w(TAG, "Shizuku 状态订阅结束: ${t.message}")
            }
        }
        scope.launch { warmUp() }
        rebuildDashboard()
    }

    // --- public API (contract) ------------------------------------------------

    fun updateSettings(transform: (AppSettings) -> AppSettings) {
        if (closed) return
        synchronized(settingsLock) {
            val current = _settings.value
            val next = try {
                sanitizeSettings(transform(current))
            } catch (t: Throwable) {
                Log.w(TAG, "updateSettings transform 异常: ${t.message}")
                return
            }
            persistSettingsLocked(next)
            _settings.value = next
        }
        rebuildDashboard()
    }

    suspend fun classifyForTest(text: String): ClassificationResult = withContext(Dispatchers.Default) {
        if (closed) {
            return@withContext ClassificationResult(
                isAd = false,
                adProbability = 0f,
                latencyMs = 0L,
                modelVersion = resolveClassifier().modelInfo.value?.version ?: "unavailable",
                label = "正常消息"
            )
        }
        val c = resolveClassifier()
        c.classify(text)
    }

    fun recordClassification(
        event: NotificationEvent,
        result: ClassificationResult,
        blocked: Boolean,
        reason: String
    ) {
        if (closed) return
        try {
            val now = System.currentTimeMillis()
            val storeAllowed = settings.value.storeAllowedHistory
            val saveRow = blocked || storeAllowed
            val item = HistoryItem(
                id = 0L,
                packageName = event.packageName,
                appLabel = event.appLabel.ifBlank { event.packageName },
                title = event.title,
                text = historyBody(event),
                adProbability = result.adProbability,
                action = if (blocked) HistoryAction.BLOCKED else HistoryAction.ALLOWED,
                reason = reason,
                timestamp = now,
                feedback = FeedbackLabel.NONE,
                modelVersion = result.modelVersion
            )
            synchronized(dbLock) {
                if (closed) return
                val db = writableDbLocked()
                db.beginTransaction()
                try {
                    if (saveRow) {
                        val values = ContentValues().apply {
                            put(COL_PACKAGE, item.packageName)
                            put(COL_APP_LABEL, item.appLabel)
                            put(COL_TITLE, item.title)
                            put(COL_TEXT, item.text)
                            put(COL_PROB, item.adProbability.toDouble())
                            put(COL_ACTION, item.action.name)
                            put(COL_REASON, item.reason)
                            put(COL_TIMESTAMP, item.timestamp)
                            put(COL_FEEDBACK, item.feedback.name)
                            put(COL_MODEL_VERSION, item.modelVersion)
                        }
                        db.insertOrThrow(TABLE_HISTORY, null, values)
                    }
                    if (!blocked) {
                        // 未拦截列表：AI 放行的通知始终入 allowed_recent（不依赖 storeAllowedHistory），
                        // 按 notificationKey 去重更新保持 id 稳定；无 key 时每次直接插入。
                        val passed = PassedNotification(
                            id = 0L,
                            packageName = event.packageName,
                            appLabel = event.appLabel.ifBlank { event.packageName },
                            title = event.title,
                            text = historyBody(event),
                            adProbability = result.adProbability,
                            modelVersion = result.modelVersion,
                            timestamp = now
                        )
                        val eventKey = event.notificationKey.ifBlank { "nokey:" + UUID.randomUUID() }
                        upsertPassedLocked(db, eventKey, passed)
                    }
                    recordDailyLocked(db, now, blocked)
                    db.setTransactionSuccessful()
                } finally {
                    db.endTransaction()
                }
                _history.value = queryHistoryLocked(db)
                _stats.value = queryStatsLocked(db)
                if (!blocked) _passedNotifications.value = queryPassedLocked(db)
            }
            rebuildDashboard()
        } catch (t: Throwable) {
            Log.w(TAG, "记录分类结果失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    /**
     * 记录一条历史样本的反馈标签（准确 / 误拦 / 未标记）。
     *
     * - 更新 DB 中 history.feedback；
     * - 同时维护统一训练记录文档（`filesDir/missed_ads_pending.jsonl`）：CORRECT/FALSE_POSITIVE 写入或替换
     *   一条 `source="feedback"` 行（同 (source, id) 原地替换，重复标记/切换标签幂等），NONE 移除该 feedback 行；
     *   只影响 feedback 行，不触碰同 id 的 `missed_ad` 漏拦行；
     * - 文档写盘成功后才更新 DB 与状态流；文档写入失败或 DB 更新失败返回 false，保持文档与 DB 原状；
     * - 未知 id / 已关闭返回 false。阻塞式小 IO + DB，请勿在主线程调用。
     */
    fun submitFeedback(id: Long, label: FeedbackLabel): Boolean {
        if (closed) return false
        try {
            synchronized(missedLock) {
                if (closed) return false
                synchronized(dbLock) {
                    if (closed) return false
                    val db = writableDbLocked()
                    val item = queryHistoryByIdLocked(db, id) ?: return false
                    val before = missedDocText
                    val after = try {
                        when (label) {
                            FeedbackLabel.NONE -> MissedAdDocument.remove(before, MissedAdDocument.FEEDBACK_SOURCE, id)
                            else -> MissedAdDocument.upsert(before, item, label)
                        }
                    } catch (t: Throwable) {
                        Log.w(TAG, "生成反馈文档失败: ${t.javaClass.simpleName}: ${t.message}")
                        return false
                    }
                    if (after != before && !writeMissedDocumentLocked(after)) return false
                    val updated = try {
                        db.beginTransaction()
                        try {
                            db.update(
                                TABLE_HISTORY,
                                ContentValues().apply { put(COL_FEEDBACK, label.name) },
                                "$COL_ID = ?",
                                arrayOf(id.toString())
                            )
                            db.setTransactionSuccessful()
                        } finally {
                            db.endTransaction()
                        }
                        true
                    } catch (t: Throwable) {
                        Log.w(TAG, "更新反馈失败: ${t.javaClass.simpleName}: ${t.message}")
                        false
                    }
                    if (!updated) {
                        if (after != before && !writeMissedDocumentLocked(before)) {
                            Log.w(TAG, "反馈更新失败且训练记录文档回滚失败")
                        }
                        return false
                    }
                    if (after != before) {
                        missedDocText = after
                        _missedDocument.value = MissedAdDocument.state(after)
                    }
                    _history.value = queryHistoryLocked(db)
                    _stats.value = queryStatsLocked(db)
                }
            }
            rebuildDashboard()
            return true
        } catch (t: Throwable) {
            Log.w(TAG, "提交反馈失败: ${t.javaClass.simpleName}: ${t.message}")
            return false
        }
    }

    fun clearHistory() {
        if (closed) return
        try {
            synchronized(dbLock) {
                if (closed) return
                val db = writableDbLocked()
                db.beginTransaction()
                try {
                    db.delete(TABLE_HISTORY, null, null)
                    db.delete(TABLE_DAILY, null, null)
                    db.delete(TABLE_ALLOWED, null, null)
                    db.setTransactionSuccessful()
                } finally {
                    db.endTransaction()
                }
                _history.value = emptyList()
                _stats.value = Stats()
                // 未拦截列表属于“记录”页数据，随清空历史一起清空；漏拦待导出文档保留供导出。
                _passedNotifications.value = emptyList()
            }
            rebuildDashboard()
        } catch (t: Throwable) {
            Log.w(TAG, "清空历史失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    fun setPackageWhitelisted(packageName: String, whitelisted: Boolean) {
        val pkg = packageName.trim()
        if (pkg.isEmpty()) return
        updateSettings { current ->
            if (whitelisted) current.copy(whitelistedPackages = current.whitelistedPackages + pkg)
            else current.copy(whitelistedPackages = current.whitelistedPackages - pkg)
        }
    }

    fun setSenderTrusted(sender: String, trusted: Boolean) {
        val normalized = NotificationPolicy.normalizeSender(sender)
        if (normalized.isEmpty()) return
        updateSettings { current ->
            if (trusted) current.copy(trustedSenders = current.trustedSenders + normalized)
            else current.copy(trustedSenders = current.trustedSenders - normalized)
        }
    }

    fun exportFeedbackJsonl(): String {
        if (closed) return ""
        return try {
            val items = synchronized(dbLock) {
                if (closed) return ""
                val db = writableDbLocked()
                val out = ArrayList<HistoryItem>()
                db.rawQuery(
                    "SELECT $COL_ID, $COL_PACKAGE, $COL_APP_LABEL, $COL_TITLE, $COL_TEXT, $COL_PROB, " +
                        "$COL_ACTION, $COL_REASON, $COL_TIMESTAMP, $COL_FEEDBACK, $COL_MODEL_VERSION " +
                        "FROM $TABLE_HISTORY WHERE $COL_FEEDBACK IN ('CORRECT','FALSE_POSITIVE') " +
                        "ORDER BY $COL_TIMESTAMP ASC, $COL_ID ASC",
                    null
                ).use { c ->
                    while (c.moveToNext()) out.add(readHistoryItem(c))
                }
                out
            }
            FeedbackExporter.toJsonl(items)
        } catch (t: Throwable) {
            Log.w(TAG, "导出反馈失败: ${t.javaClass.simpleName}: ${t.message}")
            ""
        }
    }

    // --- 未拦截列表 / 训练记录文档 --------------------------------------------

    /**
     * 标记/取消标记一条 AI 放行的通知为“漏拦”。
     * - [missed] = true：把该通知的 JSONL 行写入（同 notification_id 则原地替换）`filesDir/missed_ads_pending.jsonl`；
     * - [missed] = false：从文档删除该 id 的行。
     * 原子写（.tmp → rename）；写盘成功才更新 [missedDocument]，失败返回 false 且状态不变。
     * 未知 id / 已关闭返回 false；重复标记或重复取消是幂等的（返回 true）。
     * 阻塞式小文件 IO，建议在 IO 线程调用。
     */
    fun markMissed(id: Long, missed: Boolean): Boolean {
        if (closed) return false
        val item = _passedNotifications.value.firstOrNull { it.id == id } ?: return false
        synchronized(missedLock) {
            if (closed) return false
            val before = missedDocText
            val after = try {
                if (missed) MissedAdDocument.upsert(before, item)
                else MissedAdDocument.remove(before, id)
            } catch (t: Throwable) {
                Log.w(TAG, "生成漏拦文档失败: ${t.javaClass.simpleName}: ${t.message}")
                return false
            }
            if (after != before && !writeMissedDocumentLocked(after)) return false
            missedDocText = after
            _missedDocument.value = MissedAdDocument.state(after)
            return true
        }
    }

    /**
     * 导出统一训练记录文档（漏拦 + 准确/误拦反馈行）到 [uri]（`contentResolver.openOutputStream(uri, "wt")`
     * 写出 UTF-8 JSONL）。
     * 成功返回导出的有效行数（0 表示文档为空、未写文件），随后进入“新一轮”：
     * 清空原文档与 [missedDocument]，并把 DB 中所有非 NONE 的历史反馈标签重置为 NONE（刷新 history/stats 流）；
     * 清空文件/重置 DB 失败时仍重置内存文档状态避免重复导出，仅记录日志。
     * 打开/写入失败时保留文档、DB 与状态，异常（IOException/SecurityException 等）原样抛给调用方。
     * 阻塞式 IO，请勿在主线程调用（UI 侧应放 Dispatchers.IO 并 try/catch）。
     */
    fun exportMissedDocument(uri: Uri): Int {
        var exportedCount = 0
        synchronized(missedLock) {
            check(!closed) { "AppRepository 已关闭" }
            val content = missedDocText
            val exported = MissedAdDocument.count(content)
            if (exported == 0) return 0
            val out = appContext.contentResolver.openOutputStream(uri, "wt")
                ?: throw IOException("无法打开导出目标: $uri")
            out.use { stream ->
                stream.write(content.toByteArray(Charsets.UTF_8))
                stream.flush()
            }
            // 导出成功 = 新一轮：DB 反馈标签重置为 NONE，避免旧标记再次进入文档/迁移
            if (!resetAllFeedbackForNewRoundLocked()) {
                Log.w(TAG, "训练记录文档已导出，但重置历史反馈标签失败")
            }
            if (!writeMissedDocumentLocked("")) {
                Log.w(TAG, "训练记录文档已导出但原文件清空失败，已重置状态避免重复导出")
            }
            missedDocText = ""
            _missedDocument.value = MissedDocumentState()
            exportedCount = exported
        }
        rebuildDashboard()
        return exportedCount
    }

    /**
     * 清空统一训练记录文档（内部/测试用），同时把 DB 中所有非 NONE 的历史反馈标签重置为 NONE（新一轮）。
     * 文件清空且 DB 重置都成功返回 true，重置 [missedDocument] 并刷新 history/stats 流；
     * DB 重置失败时尽力把原文档写回并返回 false（文档/内存状态保持不变）。
     */
    fun clearMissedDocument(): Boolean {
        if (closed) return false
        val cleared = synchronized(missedLock) {
            if (closed) return false
            val before = missedDocText
            if (!writeMissedDocumentLocked("")) return false
            if (!resetAllFeedbackForNewRoundLocked()) {
                if (before.isNotEmpty() && !writeMissedDocumentLocked(before)) {
                    Log.w(TAG, "清空训练记录失败且原文档回滚失败")
                }
                return false
            }
            missedDocText = ""
            _missedDocument.value = MissedDocumentState()
            true
        }
        if (cleared) rebuildDashboard()
        return cleared
    }

    /** 当前待导出的统一训练记录文档原文（JSONL；空文档为 ""）。 */
    fun missedDocumentJsonl(): String = synchronized(missedLock) { missedDocText }

    fun refreshSystemStatus() {
        if (closed) return
        try {
            val sz = resolveShizuku()
            if (sz != null) {
                sz.refresh()
                _shizukuStatus.value = sz.status.value
                _listenerEnabled.value = sz.isNotificationListenerEnabled()
                _batteryWhitelisted.value = sz.isBatteryWhitelisted()
            } else {
                _shizukuStatus.value = ShizukuStatus()
                _listenerEnabled.value = isNotificationListenerEnabledLocally()
                _batteryWhitelisted.value = isBatteryWhitelistedLocally()
            }
            rebuildDashboard()
        } catch (t: Throwable) {
            Log.w(TAG, "刷新系统状态失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    fun onListenerConnected(connected: Boolean) {
        if (closed) return
        _listenerConnected.value = connected
        if (connected) _listenerEnabled.value = true
        rebuildDashboard()
    }

    fun close() {
        if (closed) return
        closed = true
        try {
            scope.cancel()
        } catch (_: Throwable) {
        }
        synchronized(fallbackLock) {
            try {
                fallbackClassifier?.close()
            } catch (_: Throwable) {
            }
            fallbackClassifier = null
        }
        synchronized(dbLock) {
            if (dbOpened) {
                try {
                    dbHelper.close()
                } catch (_: Throwable) {
                }
                dbOpened = false
            }
        }
    }

    // --- internals ------------------------------------------------------------

    private fun warmUp() {
        try {
            synchronized(dbLock) {
                if (closed) return
                val db = writableDbLocked()
                _history.value = queryHistoryLocked(db)
                _stats.value = queryStatsLocked(db)
                _passedNotifications.value = queryPassedLocked(db)
            }
            // DB 已可用：把 DB 里已标记的反馈迁移进统一训练记录文档（失败不影响启动）
            migrateMarkedFeedback()
            rebuildDashboard()
        } catch (t: Throwable) {
            Log.w(TAG, "加载历史数据失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    /**
     * 迁移旧反馈：DB 中已标记 CORRECT/FALSE_POSITIVE、但统一训练记录文档里还没有对应
     * `feedback` 行的历史样本，补写进文档（已有 feedback 行不覆盖；文档中缺 DB 行的旧记录保留）。
     * 写盘成功才更新内存文档/状态；失败保留原文档，下次启动重试。
     * 锁顺序：missedLock → dbLock（与 submitFeedback/export/clear 一致）。
     */
    private fun migrateMarkedFeedback() {
        try {
            synchronized(missedLock) {
                if (closed) return
                val before = missedDocText
                val existing = MissedAdDocument.keys(before)
                var after = before
                synchronized(dbLock) {
                    if (closed) return
                    val db = writableDbLocked()
                    for (item in queryMarkedFeedbackLocked(db)) {
                        val key = MissedAdDocument.Key(MissedAdDocument.FEEDBACK_SOURCE, item.id)
                        if (key in existing) continue
                        after = MissedAdDocument.upsert(after, item, item.feedback)
                    }
                }
                if (after != before) {
                    if (writeMissedDocumentLocked(after)) {
                        missedDocText = after
                        _missedDocument.value = MissedAdDocument.state(after)
                    } else {
                        Log.w(TAG, "反馈迁移写入训练记录文档失败，保留原文档待下次重试")
                    }
                }
            }
        } catch (t: Throwable) {
            Log.w(TAG, "迁移已标记反馈到训练记录文档失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    /**
     * 新一轮反馈：把 DB 中所有已标记（CORRECT/FALSE_POSITIVE）的历史反馈重置为 NONE，
     * 并刷新 history/stats 流。调用方需持有 [missedLock]；内部取 [dbLock]。
     * 失败返回 false（事务回滚，状态流保持不变）。
     */
    private fun resetAllFeedbackForNewRoundLocked(): Boolean {
        return try {
            synchronized(dbLock) {
                if (closed) return false
                val db = writableDbLocked()
                db.beginTransaction()
                try {
                    db.execSQL(
                        "UPDATE $TABLE_HISTORY SET $COL_FEEDBACK = ? WHERE $COL_FEEDBACK != ?",
                        arrayOf<Any>(FeedbackLabel.NONE.name, FeedbackLabel.NONE.name)
                    )
                    db.setTransactionSuccessful()
                } finally {
                    db.endTransaction()
                }
                _history.value = queryHistoryLocked(db)
                _stats.value = queryStatsLocked(db)
                true
            }
        } catch (t: Throwable) {
            Log.w(TAG, "重置历史反馈标签失败: ${t.javaClass.simpleName}: ${t.message}")
            false
        }
    }

    // --- 训练记录文档（纯文件，不依赖 DB） ------------------------------------

    private fun restoreMissedDocument() {
        synchronized(missedLock) {
            var raw = ""
            try {
                val file = missedDocFile()
                if (file.isFile) raw = file.readText(Charsets.UTF_8)
            } catch (t: Throwable) {
                Log.w(TAG, "读取漏拦文档失败，按空文档处理: ${t.javaClass.simpleName}: ${t.message}")
                raw = ""
            }
            val clean = try {
                MissedAdDocument.sanitize(raw)
            } catch (_: Throwable) {
                ""
            }
            missedDocText = clean
            _missedDocument.value = MissedAdDocument.state(clean)
            if (clean != raw) {
                // 文件存在但含损坏/不规范行：尽力重写为规范内容；失败只记录，不影响启动
                writeMissedDocumentLocked(clean)
            }
        }
    }

    private fun missedDocFile(): File = File(appContext.filesDir, MISSED_DOC_FILE)

    /**
     * 原子写漏拦文档（先写 `.tmp` 再 rename 覆盖；空文本表示清空，保留空文件）。
     * 失败返回 false（临时文件已清理，原文件保持旧内容）。
     */
    private fun writeMissedDocumentLocked(text: String): Boolean {
        var tmp: File? = null
        return try {
            val doc = missedDocFile()
            val dir = doc.parentFile
            if (dir != null && !dir.exists()) dir.mkdirs()
            val temp = File(dir, doc.name + ".tmp")
            tmp = temp
            temp.writeText(text, Charsets.UTF_8)
            if (!temp.renameTo(doc)) {
                try {
                    Files.move(
                        temp.toPath(),
                        doc.toPath(),
                        StandardCopyOption.REPLACE_EXISTING,
                        StandardCopyOption.ATOMIC_MOVE
                    )
                } catch (_: java.nio.file.AtomicMoveNotSupportedException) {
                    Files.move(temp.toPath(), doc.toPath(), StandardCopyOption.REPLACE_EXISTING)
                }
            }
            true
        } catch (t: Throwable) {
            Log.w(TAG, "写入漏拦文档失败: ${t.javaClass.simpleName}: ${t.message}")
            try {
                tmp?.delete()
            } catch (_: Throwable) {
            }
            false
        }
    }

    private fun writableDbLocked(): SQLiteDatabase {
        val db = dbHelper.writableDatabase
        dbOpened = true
        return db
    }

    private fun resolveClassifier(): AiTextClassifier {
        classifier?.let { return it }
        AppGraph.classifierOrNull()?.let { return it }
        return synchronized(fallbackLock) {
            fallbackClassifier ?: OnnxAdClassifier(appContext).also { it.initialize(); fallbackClassifier = it }
        }
    }

    private fun resolveShizuku(): ShizukuManager? = shizuku ?: AppGraph.shizukuOrNull()

    private fun historyBody(event: NotificationEvent): String {
        val text = event.text
        val big = event.bigText
        return if (big.isNotBlank() && (text.isBlank() || (big.contains(text) || big.length > text.length))) big else text
    }

    private fun recordDailyLocked(db: SQLiteDatabase, timestampMs: Long, blocked: Boolean) {
        val day = try {
            java.time.Instant.ofEpochMilli(timestampMs)
                .atZone(java.time.ZoneId.systemDefault())
                .toLocalDate()
                .toString()
        } catch (_: Throwable) {
            LocalDate.now().toString()
        }
        val blockedInt = if (blocked) 1 else 0
        val values = ContentValues().apply {
            put(COL_DAY, day)
            put(COL_SCANNED, 1)
            put(COL_BLOCKED, blockedInt)
        }
        val rowId = db.insertWithOnConflict(TABLE_DAILY, null, values, SQLiteDatabase.CONFLICT_IGNORE)
        if (rowId == -1L) {
            db.execSQL(
                "UPDATE $TABLE_DAILY SET $COL_SCANNED = $COL_SCANNED + 1, $COL_BLOCKED = $COL_BLOCKED + ? " +
                    "WHERE $COL_DAY = ?",
                arrayOf<Any>(blockedInt, day)
            )
        }
    }

    private fun queryHistoryLocked(db: SQLiteDatabase): List<HistoryItem> {
        val out = ArrayList<HistoryItem>()
        db.rawQuery(
            "SELECT $COL_ID, $COL_PACKAGE, $COL_APP_LABEL, $COL_TITLE, $COL_TEXT, $COL_PROB, " +
                "$COL_ACTION, $COL_REASON, $COL_TIMESTAMP, $COL_FEEDBACK, $COL_MODEL_VERSION " +
                "FROM $TABLE_HISTORY ORDER BY $COL_TIMESTAMP DESC, $COL_ID DESC",
            null
        ).use { c ->
            while (c.moveToNext()) out.add(readHistoryItem(c))
        }
        return out
    }

    private fun queryHistoryByIdLocked(db: SQLiteDatabase, id: Long): HistoryItem? {
        db.rawQuery(
            "SELECT $COL_ID, $COL_PACKAGE, $COL_APP_LABEL, $COL_TITLE, $COL_TEXT, $COL_PROB, " +
                "$COL_ACTION, $COL_REASON, $COL_TIMESTAMP, $COL_FEEDBACK, $COL_MODEL_VERSION " +
                "FROM $TABLE_HISTORY WHERE $COL_ID = ?",
            arrayOf(id.toString())
        ).use { c ->
            return if (c.moveToFirst()) readHistoryItem(c) else null
        }
    }

    /** DB 中所有已标记反馈（CORRECT/FALSE_POSITIVE）的历史样本，按时间正序（用于迁移进文档）。 */
    private fun queryMarkedFeedbackLocked(db: SQLiteDatabase): List<HistoryItem> {
        val out = ArrayList<HistoryItem>()
        db.rawQuery(
            "SELECT $COL_ID, $COL_PACKAGE, $COL_APP_LABEL, $COL_TITLE, $COL_TEXT, $COL_PROB, " +
                "$COL_ACTION, $COL_REASON, $COL_TIMESTAMP, $COL_FEEDBACK, $COL_MODEL_VERSION " +
                "FROM $TABLE_HISTORY WHERE $COL_FEEDBACK IN ('CORRECT','FALSE_POSITIVE') " +
                "ORDER BY $COL_TIMESTAMP ASC, $COL_ID ASC",
            null
        ).use { c ->
            while (c.moveToNext()) out.add(readHistoryItem(c))
        }
        return out
    }

    private fun readHistoryItem(c: Cursor): HistoryItem {
        val action = try {
            HistoryAction.valueOf(c.getString(6) ?: "")
        } catch (_: Throwable) {
            HistoryAction.BLOCKED
        }
        val feedback = try {
            FeedbackLabel.valueOf(c.getString(9) ?: "")
        } catch (_: Throwable) {
            FeedbackLabel.NONE
        }
        return HistoryItem(
            id = c.getLong(0),
            packageName = c.getString(1) ?: "",
            appLabel = c.getString(2) ?: "",
            title = c.getString(3) ?: "",
            text = c.getString(4) ?: "",
            adProbability = c.getFloat(5),
            action = action,
            reason = c.getString(7) ?: "",
            timestamp = c.getLong(8),
            feedback = feedback,
            modelVersion = c.getString(10) ?: ""
        )
    }

    /**
     * 写入/更新一条 allowed_recent 记录（保持 id 稳定）并裁剪到最近 [PASSED_LIMIT] 条。
     * 必须已在事务/`dbLock` 内调用。
     */
    private fun upsertPassedLocked(db: SQLiteDatabase, eventKey: String, item: PassedNotification) {
        val inserted = db.insertWithOnConflict(
            TABLE_ALLOWED,
            null,
            ContentValues().apply {
                put(COL_EVENT_KEY, eventKey)
                put(COL_PACKAGE, item.packageName)
                put(COL_APP_LABEL, item.appLabel)
                put(COL_TITLE, item.title)
                put(COL_TEXT, item.text)
                put(COL_PROB, item.adProbability.toDouble())
                put(COL_MODEL_VERSION, item.modelVersion)
                put(COL_TIMESTAMP, item.timestamp)
            },
            SQLiteDatabase.CONFLICT_IGNORE
        )
        if (inserted == -1L) {
            // event_key 已存在：原行原地更新（id 不变），刷新内容与时间戳
            db.update(
                TABLE_ALLOWED,
                ContentValues().apply {
                    put(COL_PACKAGE, item.packageName)
                    put(COL_APP_LABEL, item.appLabel)
                    put(COL_TITLE, item.title)
                    put(COL_TEXT, item.text)
                    put(COL_PROB, item.adProbability.toDouble())
                    put(COL_MODEL_VERSION, item.modelVersion)
                    put(COL_TIMESTAMP, item.timestamp)
                },
                "$COL_EVENT_KEY = ?",
                arrayOf(eventKey)
            )
        }
        db.execSQL(
            "DELETE FROM $TABLE_ALLOWED WHERE $COL_ID NOT IN (" +
                "SELECT $COL_ID FROM $TABLE_ALLOWED ORDER BY $COL_TIMESTAMP DESC, $COL_ID DESC LIMIT $PASSED_LIMIT)"
        )
    }

    /** 按 timestamp 倒序（同 timestamp 用 id 倒序）读取未拦截列表。 */
    private fun queryPassedLocked(db: SQLiteDatabase): List<PassedNotification> {
        val out = ArrayList<PassedNotification>()
        db.rawQuery(
            "SELECT $COL_ID, $COL_PACKAGE, $COL_APP_LABEL, $COL_TITLE, $COL_TEXT, $COL_PROB, " +
                "$COL_MODEL_VERSION, $COL_TIMESTAMP FROM $TABLE_ALLOWED " +
                "ORDER BY $COL_TIMESTAMP DESC, $COL_ID DESC",
            null
        ).use { c ->
            while (c.moveToNext()) {
                out.add(
                    PassedNotification(
                        id = c.getLong(0),
                        packageName = c.getString(1) ?: "",
                        appLabel = c.getString(2) ?: "",
                        title = c.getString(3) ?: "",
                        text = c.getString(4) ?: "",
                        adProbability = c.getFloat(5),
                        modelVersion = c.getString(6) ?: "",
                        timestamp = c.getLong(7)
                    )
                )
            }
        }
        return out
    }

    private fun queryStatsLocked(db: SQLiteDatabase): Stats {
        var totalScanned = 0
        var totalBlocked = 0
        var todayScanned = 0
        var todayBlocked = 0
        db.rawQuery("SELECT $COL_DAY, $COL_SCANNED, $COL_BLOCKED FROM $TABLE_DAILY", null).use { c ->
            val today = LocalDate.now().toString()
            while (c.moveToNext()) {
                val day = c.getString(0) ?: ""
                val scanned = c.getInt(1)
                val blocked = c.getInt(2)
                totalScanned += scanned
                totalBlocked += blocked
                if (day == today) {
                    todayScanned += scanned
                    todayBlocked += blocked
                }
            }
        }
        var feedbackCount = 0
        var falsePositives = 0
        var correct = 0
        db.rawQuery("SELECT $COL_FEEDBACK, COUNT(*) FROM $TABLE_HISTORY GROUP BY $COL_FEEDBACK", null).use { c ->
            while (c.moveToNext()) {
                val label = c.getString(0) ?: ""
                val count = c.getInt(1)
                when (label) {
                    FeedbackLabel.CORRECT.name -> {
                        correct += count
                        feedbackCount += count
                    }
                    FeedbackLabel.FALSE_POSITIVE.name -> {
                        falsePositives += count
                        feedbackCount += count
                    }
                }
            }
        }
        return Stats(
            totalScanned = totalScanned,
            totalBlocked = totalBlocked,
            todayBlocked = todayBlocked,
            todayScanned = todayScanned,
            feedbackCount = feedbackCount,
            falsePositives = falsePositives,
            correctFeedback = correct
        )
    }

    private fun rebuildDashboard() {
        if (closed) return
        synchronized(dashboardLock) {
            val currentSettings = _settings.value
            val currentStats = _stats.value
            val currentHistory = _history.value
            val currentModelInfo = _modelInfo.value
            val currentShizuku = _shizukuStatus.value
            _dashboard.value = DashboardState(
                protectionEnabled = currentSettings.enabled,
                listenerConnected = _listenerConnected.value,
                listenerEnabled = _listenerEnabled.value,
                shizuku = currentShizuku,
                batteryWhitelisted = _batteryWhitelisted.value,
                modelReady = currentModelInfo?.ready == true,
                modelInfo = currentModelInfo,
                settings = currentSettings,
                stats = currentStats,
                recent = currentHistory.take(RECENT_LIMIT)
            )
        }
    }

    private fun sanitizeSettings(s: AppSettings): AppSettings {
        val threshold = if (s.threshold.isNaN()) DEFAULT_THRESHOLD else s.threshold.coerceIn(0f, 1f)
        return s.copy(
            threshold = threshold,
            monitoredPackages = s.monitoredPackages.filter { it.isNotBlank() }.toSet(),
            whitelistedPackages = s.whitelistedPackages.filter { it.isNotBlank() }.toSet(),
            trustedSenders = s.trustedSenders.map { NotificationPolicy.normalizeSender(it) }
                .filter { it.isNotEmpty() }.toSet(),
            darkMode = s.darkMode.coerceIn(0, 2)
        )
    }

    private fun loadSettings(): AppSettings {
        val defaults = AppSettings()
        return try {
            AppSettings(
                enabled = prefs.getBoolean(KEY_ENABLED, defaults.enabled),
                threshold = prefs.getFloat(KEY_THRESHOLD, defaults.threshold)
                    .let { if (it.isNaN()) defaults.threshold else it.coerceIn(0f, 1f) },
                monitorAllApps = prefs.getBoolean(KEY_MONITOR_ALL, defaults.monitorAllApps),
                monitoredPackages = prefs.getStringSet(KEY_MONITORED, null)
                    ?.filter { it.isNotBlank() }?.toSet() ?: defaults.monitoredPackages,
                whitelistedPackages = prefs.getStringSet(KEY_WHITELISTED, null)
                    ?.filter { it.isNotBlank() }?.toSet() ?: defaults.whitelistedPackages,
                trustedSenders = prefs.getStringSet(KEY_TRUSTED, null)
                    ?.map { NotificationPolicy.normalizeSender(it) }?.filter { it.isNotEmpty() }?.toSet()
                    ?: defaults.trustedSenders,
                storeAllowedHistory = prefs.getBoolean(KEY_STORE_ALLOWED, defaults.storeAllowedHistory),
                darkMode = prefs.getInt(KEY_DARK_MODE, defaults.darkMode).coerceIn(0, 2),
                removeFromRecentsOnLeave = prefs.getBoolean(
                    KEY_REMOVE_FROM_RECENTS_ON_LEAVE,
                    defaults.removeFromRecentsOnLeave
                ),
                onboarded = prefs.getBoolean(KEY_ONBOARDED, defaults.onboarded)
            )
        } catch (t: Throwable) {
            Log.w(TAG, "读取设置失败，使用默认值: ${t.message}")
            defaults
        }
    }

    private fun persistSettingsLocked(s: AppSettings) {
        prefs.edit()
            .putBoolean(KEY_ENABLED, s.enabled)
            .putFloat(KEY_THRESHOLD, s.threshold)
            .putBoolean(KEY_MONITOR_ALL, s.monitorAllApps)
            .putStringSet(KEY_MONITORED, HashSet(s.monitoredPackages))
            .putStringSet(KEY_WHITELISTED, HashSet(s.whitelistedPackages))
            .putStringSet(KEY_TRUSTED, HashSet(s.trustedSenders))
            .putBoolean(KEY_STORE_ALLOWED, s.storeAllowedHistory)
            .putInt(KEY_DARK_MODE, s.darkMode)
            .putBoolean(KEY_REMOVE_FROM_RECENTS_ON_LEAVE, s.removeFromRecentsOnLeave)
            .putBoolean(KEY_ONBOARDED, s.onboarded)
            .apply()
    }

    private fun isNotificationListenerEnabledLocally(): Boolean {
        return try {
            val flat = Settings.Secure.getString(
                appContext.contentResolver, "enabled_notification_listeners"
            ) ?: ""
            val pkg = appContext.packageName
            val matched = flat.split(':').any { entry ->
                val cn = ComponentName.unflattenFromString(entry) ?: return@any false
                cn.packageName == pkg
            }
            matched || NotificationManagerCompat.getEnabledListenerPackages(appContext).contains(pkg)
        } catch (_: Throwable) {
            false
        }
    }

    private fun isBatteryWhitelistedLocally(): Boolean {
        return try {
            val pm = appContext.getSystemService(Context.POWER_SERVICE) as? PowerManager
            pm?.isIgnoringBatteryOptimizations(appContext.packageName) ?: false
        } catch (_: Throwable) {
            false
        }
    }

    // --- SQLite ---------------------------------------------------------------

    private class HistoryDbHelper(context: Context) :
        SQLiteOpenHelper(context, DB_NAME, null, DB_VERSION) {

        override fun onConfigure(db: SQLiteDatabase) {
            super.onConfigure(db)
            try {
                db.enableWriteAheadLogging()
            } catch (_: Throwable) {
            }
        }

        override fun onCreate(db: SQLiteDatabase) {
            db.execSQL(
                "CREATE TABLE $TABLE_HISTORY (" +
                    "$COL_ID INTEGER PRIMARY KEY AUTOINCREMENT, " +
                    "$COL_PACKAGE TEXT NOT NULL, " +
                    "$COL_APP_LABEL TEXT NOT NULL, " +
                    "$COL_TITLE TEXT NOT NULL, " +
                    "$COL_TEXT TEXT NOT NULL, " +
                    "$COL_PROB REAL NOT NULL, " +
                    "$COL_ACTION TEXT NOT NULL, " +
                    "$COL_REASON TEXT NOT NULL, " +
                    "$COL_TIMESTAMP INTEGER NOT NULL, " +
                    "$COL_FEEDBACK TEXT NOT NULL DEFAULT 'NONE', " +
                    "$COL_MODEL_VERSION TEXT NOT NULL DEFAULT '')"
            )
            db.execSQL(
                "CREATE INDEX idx_history_timestamp ON $TABLE_HISTORY ($COL_TIMESTAMP DESC)"
            )
            db.execSQL(
                "CREATE TABLE $TABLE_DAILY (" +
                    "$COL_DAY TEXT PRIMARY KEY, " +
                    "$COL_SCANNED INTEGER NOT NULL DEFAULT 0, " +
                    "$COL_BLOCKED INTEGER NOT NULL DEFAULT 0)"
            )
            db.execSQL(CREATE_TABLE_ALLOWED_SQL)
            db.execSQL(CREATE_ALLOWED_INDEX_SQL)
        }

        /**
         * 仅做增量升级：v1 → v2 只新增 allowed_recent（IF NOT EXISTS）；绝不 DROP，
         * 保护升级用户的 history / daily_stats 数据。
         */
        override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
            if (oldVersion < 2) {
                db.execSQL(CREATE_TABLE_ALLOWED_SQL)
                db.execSQL(CREATE_ALLOWED_INDEX_SQL)
            }
        }
    }

    companion object {
        private const val TAG = "AppRepository"

        const val PREFS_NAME = "adeona_prefs"
        const val DB_NAME = "adeona.db"
        const val DB_VERSION = 2
        const val DEFAULT_THRESHOLD = 0.75f
        const val RECENT_LIMIT = 50

        /** 未拦截列表（allowed_recent）最多保留的条数。 */
        const val PASSED_LIMIT = 200

        /** 漏拦待导出文档的文件名（位于 `filesDir`）。 */
        const val MISSED_DOC_FILE = "missed_ads_pending.jsonl"

        private const val KEY_ENABLED = "enabled"
        private const val KEY_THRESHOLD = "threshold"
        private const val KEY_MONITOR_ALL = "monitor_all_apps"
        private const val KEY_MONITORED = "monitored_packages"
        private const val KEY_WHITELISTED = "whitelisted_packages"
        private const val KEY_TRUSTED = "trusted_senders"
        private const val KEY_STORE_ALLOWED = "store_allowed_history"
        private const val KEY_DARK_MODE = "dark_mode"
        private const val KEY_REMOVE_FROM_RECENTS_ON_LEAVE = "remove_from_recents_on_leave"
        private const val KEY_ONBOARDED = "onboarded"

        private const val TABLE_HISTORY = "history"
        private const val TABLE_DAILY = "daily_stats"
        private const val TABLE_ALLOWED = "allowed_recent"
        private const val COL_ID = "id"
        private const val COL_EVENT_KEY = "event_key"
        private const val COL_PACKAGE = "package_name"
        private const val COL_APP_LABEL = "app_label"
        private const val COL_TITLE = "title"
        private const val COL_TEXT = "text"
        private const val COL_PROB = "ad_probability"
        private const val COL_ACTION = "action"
        private const val COL_REASON = "reason"
        private const val COL_TIMESTAMP = "timestamp"
        private const val COL_FEEDBACK = "feedback"
        private const val COL_MODEL_VERSION = "model_version"
        private const val COL_DAY = "day"
        private const val COL_SCANNED = "scanned"
        private const val COL_BLOCKED = "blocked"

        private const val CREATE_TABLE_ALLOWED_SQL =
            "CREATE TABLE IF NOT EXISTS $TABLE_ALLOWED (" +
                "$COL_ID INTEGER PRIMARY KEY AUTOINCREMENT, " +
                "$COL_EVENT_KEY TEXT UNIQUE NOT NULL, " +
                "$COL_PACKAGE TEXT NOT NULL, " +
                "$COL_APP_LABEL TEXT NOT NULL, " +
                "$COL_TITLE TEXT NOT NULL, " +
                "$COL_TEXT TEXT NOT NULL, " +
                "$COL_PROB REAL NOT NULL, " +
                "$COL_MODEL_VERSION TEXT NOT NULL DEFAULT '', " +
                "$COL_TIMESTAMP INTEGER NOT NULL)"

        private const val CREATE_ALLOWED_INDEX_SQL =
            "CREATE INDEX IF NOT EXISTS idx_allowed_timestamp ON $TABLE_ALLOWED ($COL_TIMESTAMP DESC)"
    }
}
