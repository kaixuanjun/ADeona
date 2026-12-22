package com.adeona.app.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** 开机或应用更新后恢复常驻状态通知（受系统后台启动策略约束，失败时静默降级）。 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        when (intent?.action) {
            Intent.ACTION_BOOT_COMPLETED,
            Intent.ACTION_MY_PACKAGE_REPLACED -> GuardService.start(context)
        }
    }
}
