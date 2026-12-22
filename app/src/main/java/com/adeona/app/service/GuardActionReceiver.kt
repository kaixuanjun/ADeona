package com.adeona.app.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import com.adeona.app.core.AppGraph

/** 常驻通知上的“暂停保护”操作。 */
class GuardActionReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        if (intent?.action != GuardService.ACTION_PAUSE) return
        try {
            if (AppGraph.isInitialized()) {
                AppGraph.repository.updateSettings { it.copy(enabled = false) }
            }
        } catch (t: Throwable) {
            Log.w("GuardActionReceiver", "暂停保护失败: ${t.message}")
        }
        GuardService.stop(context)
    }
}
