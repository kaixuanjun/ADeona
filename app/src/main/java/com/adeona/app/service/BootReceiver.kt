package com.adeona.app.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** 开机或应用更新后恢复常驻状态通知（受系统后台启动策略约束，失败时静默降级）。 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        when (intent?.action) {
            Intent.ACTION_BOOT_COMPLETED,
            Intent.ACTION_MY_PACKAGE_REPLACED -> {
                try {
                    GuardService.start(context)
                    // 即使本次后台启动被系统拒绝，看门狗也能在稍后再次尝试并做权限自愈。
                    GuardWatchdog.schedule(context)
                    // 开机/更新后权限可能仍在，但系统未必立即绑定监听服务。
                    ListenerConnection.reconnectIfNeeded(context, force = true)
                } catch (_: Throwable) {
                }
            }
        }
    }
}
