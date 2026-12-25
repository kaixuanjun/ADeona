package com.adeona.app.core.shizuku

/**
 * Pure builders for the shell commands executed through Shizuku (docs/CONTRACTS.md 2.6).
 *
 * Kept free of Android imports so command construction is covered by JVM unit tests.
 * [ShizukuManager] passes these strings to `IShizukuService.newProcess(["sh", "-c", command])`.
 */
object ShizukuCommands {

    const val PACKAGE: String = "com.adeona.app"
    const val LISTENER_COMPONENT: String =
        "com.adeona.app/com.adeona.app.service.AdGuardListenerService"
    const val APP_OP_RECEIVE_SENSITIVE_NOTIFICATIONS: String = "RECEIVE_SENSITIVE_NOTIFICATIONS"
    const val APP_OP_POST_NOTIFICATION: String = "POST_NOTIFICATION"
    const val PERMISSION_POST_NOTIFICATIONS: String = "android.permission.POST_NOTIFICATIONS"
    const val PERMISSION_WRITE_SECURE_SETTINGS: String =
        "android.permission.WRITE_SECURE_SETTINGS"
    const val BATTERY_WHITELIST_ACTION: String = "+"

    /** `cmd notification allow_listener <pkg>/<listener service>` */
    fun allowListener(component: String = LISTENER_COMPONENT): String =
        "cmd notification allow_listener $component"

    /** `pm grant <pkg> android.permission.POST_NOTIFICATIONS` (Android 13+). */
    fun grantPostNotificationPermission(packageName: String = PACKAGE): String =
        "pm grant $packageName $PERMISSION_POST_NOTIFICATIONS"

    /**
     * `pm grant <pkg> android.permission.WRITE_SECURE_SETTINGS`
     *
     * 一次性授予常驻直修能力：之后即使 Shizuku 服务停止，应用也能直接写回通知监听设置。
     */
    fun grantWriteSecureSettings(packageName: String = PACKAGE): String =
        "pm grant $packageName $PERMISSION_WRITE_SECURE_SETTINGS"

    /** Reset the app-level "all notifications" app-op to allow (Android 13+). */
    fun postNotificationAppOp(packageName: String = PACKAGE): String =
        "appops set $packageName $APP_OP_POST_NOTIFICATION allow"

    /**
     * `appops set <pkg> RECEIVE_SENSITIVE_NOTIFICATIONS allow` — only meaningful on API 35+.
     */
    fun sensitiveNotificationAppOp(packageName: String = PACKAGE): String =
        "appops set $packageName $APP_OP_RECEIVE_SENSITIVE_NOTIFICATIONS allow"

    /** `dumpsys deviceidle whitelist +<pkg>` */
    fun batteryWhitelist(packageName: String = PACKAGE): String =
        "dumpsys deviceidle whitelist $BATTERY_WHITELIST_ACTION$packageName"

    /** `cmd notification cancel <id> <pkg>` */
    fun cancelNotification(packageName: String, id: Int): String =
        "cmd notification cancel $id $packageName"

    /** argv handed to `IShizukuService.newProcess`. */
    fun shellArgs(command: String): Array<String> = arrayOf("sh", "-c", command)

    /** RECEIVE_SENSITIVE_NOTIFICATIONS app-op support is API 35 (Android 15) and newer. */
    fun isAppOpSupported(apiLevel: Int): Boolean = apiLevel >= 35
}
