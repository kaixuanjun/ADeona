package com.adeona.app

import android.app.Application
import android.util.Log
import com.adeona.app.core.AppGraph

class AdeonaApp : Application() {

    override fun onCreate() {
        super.onCreate()
        try {
            AppGraph.init(this)
        } catch (t: Throwable) {
            Log.w("AdeonaApp", "AppGraph 初始化失败: ${t.javaClass.simpleName}: ${t.message}", t)
            return
        }
        // 启动时在后台协程里按 12h 节流自动检查更新；不阻塞启动、不自动安装、不自动上传数据。
        try {
            AppGraph.updateManager.autoCheckIfDue()
        } catch (t: Throwable) {
            Log.w("AdeonaApp", "启动自动检查更新失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }
}
