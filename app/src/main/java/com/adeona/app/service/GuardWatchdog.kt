package com.adeona.app.service

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.SystemClock
import android.util.Log

/**
 * 独立于 [GuardService] 进程生命周期的看门狗。
 *
 * 常驻服务被系统/厂商省电策略回收时，应用内的 60 秒协程循环也会一起消失，
 * 导致通知使用权和常驻通知无人修复。这里用 AlarmManager 安排一个随时可唤醒
 * 应用进程的 PendingIntent；触发后由 [GuardWatchdogReceiver] 重启服务并补一次
 * 权限/监听自愈。进入 Doze 时 `setAndAllowWhileIdle` 仍会被系统放行。
 */
object GuardWatchdog {

    private const val TAG = "GuardWatchdog"
    internal const val ACTION_WATCHDOG = "com.adeona.app.action.GUARD_WATCHDOG"
    private const val REQUEST_CODE = 2101

    /** 看门狗唤醒间隔；与 GuardService 的 60 秒应用内循环互为冗余。 */
    internal const val INTERVAL_MS = 15L * 60L * 1000L

    fun schedule(context: Context) {
        val app = context.applicationContext ?: context
        try {
            val alarmManager = app.getSystemService(AlarmManager::class.java) ?: return
            alarmManager.setAndAllowWhileIdle(
                AlarmManager.ELAPSED_REALTIME_WAKEUP,
                SystemClock.elapsedRealtime() + INTERVAL_MS,
                watchdogIntent(app)
            )
            Log.i(TAG, "已安排下一轮看门狗唤醒（${INTERVAL_MS / 1000}s 后）")
        } catch (t: Throwable) {
            Log.w(TAG, "安排看门狗唤醒失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    fun cancel(context: Context) {
        val app = context.applicationContext ?: context
        try {
            val alarmManager = app.getSystemService(AlarmManager::class.java) ?: return
            alarmManager.cancel(watchdogIntent(app))
            Log.i(TAG, "已取消看门狗唤醒")
        } catch (t: Throwable) {
            Log.w(TAG, "取消看门狗唤醒失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    private fun watchdogIntent(context: Context): PendingIntent {
        val intent = Intent(context, GuardWatchdogReceiver::class.java)
            .setAction(ACTION_WATCHDOG)
        return PendingIntent.getBroadcast(
            context,
            REQUEST_CODE,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
    }
}
