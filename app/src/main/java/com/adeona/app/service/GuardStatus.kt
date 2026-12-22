package com.adeona.app.service

import com.adeona.app.core.model.DashboardState

/**
 * 常驻通知中的一行状态文案，和服务层解耦以便单元测试。
 * 这里只陈述可观测事实：监听是否连接、模型是否就绪。
 *
 * 主拦截路径是已授权监听服务的 cancelNotification，不需要 Shizuku；
 * Shizuku 只负责免 root 授权与撤销兜底，因此不能因为没有 Shizuku 权限
 * 就把真实拦截能力写成“仅监测”。
 */
internal fun guardStatusLine(state: DashboardState): String {
    val stage = when {
        !state.protectionEnabled -> "保护已暂停"
        // A live listener connection is authoritative: Settings.Secure can lag
        // behind onListenerConnected after external/ADB/Shizuku grants, so never
        // show “waiting for access” while the service is actually connected.
        !state.listenerConnected && !state.listenerEnabled -> "等待开启通知使用权"
        !state.listenerConnected -> "等待通知监听连接"
        !state.modelReady -> "AI 模型加载中"
        else -> "通知监听已连接 · 广告拦截已就绪"
    }
    val shizukuNote = if (state.protectionEnabled && state.listenerConnected && state.modelReady &&
        !state.shizuku.permission
    ) " · Shizuku 增强未开启" else ""
    return "$stage$shizukuNote · 今日已拦截 ${state.stats.todayBlocked} 条"
}
