package com.adeona.app.core.update

import com.adeona.app.BuildConfig

/** 自动更新阶段（客户端与模型各自维护一份）。 */
enum class UpdatePhase {
    IDLE,
    CHECKING,
    UP_TO_DATE,
    AVAILABLE,
    DOWNLOADING,
    READY_TO_INSTALL,
    INSTALLING,
    APPLYING,
    FAILED
}

/** 客户端 APK 更新清单（服务器 client.json）。 */
data class ClientUpdate(
    val versionCode: Int,
    val versionName: String,
    val apkUrl: String,
    val sha256: String,
    val sizeBytes: Long = 0,
    val notes: String = "",
    /** 备用下载线路（国内镜像等）；主地址失败时依次尝试，内容仍需通过同一 SHA-256 校验。 */
    val mirrors: List<String> = emptyList()
) {
    val downloadUrls: List<String> get() = (listOf(apkUrl) + mirrors).distinct()
}

/** 更新页面/设置卡片的唯一状态源。 */
data class UpdateUiState(
    val checking: Boolean = false,
    val currentVersionName: String = BuildConfig.VERSION_NAME,
    val client: ClientUpdate? = null,
    val clientPhase: UpdatePhase = UpdatePhase.IDLE,
    val clientProgress: Int = 0,
    val clientError: String? = null,
    val modelVersion: String? = null,
    val latestModelVersion: String? = null,
    val modelPhase: UpdatePhase = UpdatePhase.IDLE,
    val modelProgress: Int = 0,
    val modelError: String? = null,
    val lastCheckedAt: Long = 0,
    val message: String? = null
)
