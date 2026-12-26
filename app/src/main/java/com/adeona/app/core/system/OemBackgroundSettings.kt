package com.adeona.app.core.system

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings

/**
 * 厂商自启动 / 后台管理页入口与保活指引。
 *
 * 国产 ROM 的「一键清理」常会同时杀后台进程、清掉最近任务；不同厂商的电池白名单、自启动、
 * 后台高耗电、最近任务锁定是分开的开关。这里按品牌尝试打开对应管理页，失败时依次回退到
 * 系统电池优化列表、应用详情，用户总能在系统设置里完成设置。
 */
object OemBackgroundSettings {

    private data class VendorSpec(
        val keys: Set<String>,
        val label: String,
        val components: List<String>,
        val actions: List<String>,
        val steps: String,
    )

    private val specs = listOf(
        VendorSpec(
            keys = setOf("xiaomi", "redmi", "poco"),
            label = "小米 / 红米",
            components = listOf(
                "com.miui.securitycenter/com.miui.permcenter.autostart.AutoStartManagementActivity",
            ),
            actions = listOf("miui.intent.action.OP_AUTO_START"),
            steps = "设置 → 应用设置 → 应用管理 → ADeona → 打开「自启动」，省电策略选「无限制」；打开最近任务，长按 ADeona 卡片点锁定。",
        ),
        VendorSpec(
            keys = setOf("huawei"),
            label = "华为",
            components = listOf(
                "com.huawei.systemmanager/com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity",
                "com.huawei.systemmanager/com.huawei.systemmanager.appcontrol.activity.StartupAppControlActivity",
            ),
            actions = listOf("com.huawei.systemmanager.optimize.process.ProtectActivity"),
            steps = "设置 → 应用 → 应用启动管理 → ADeona → 关闭自动管理，允许自启动、关联启动、后台活动；最近任务中下滑/长按卡片锁定。",
        ),
        VendorSpec(
            keys = setOf("honor"),
            label = "荣耀",
            components = listOf(
                "com.hihonor.systemmanager/com.hihonor.systemmanager.startupmgr.ui.StartupNormalAppListActivity",
                "com.hihonor.systemmanager/com.hihonor.systemmanager.appcontrol.activity.StartupAppControlActivity",
            ),
            actions = listOf("com.hihonor.systemmanager.optimize.process.ProtectActivity"),
            steps = "设置 → 应用 → 应用启动管理 → ADeona → 关闭自动管理，允许自启动、关联启动、后台活动；最近任务中锁定卡片。",
        ),
        VendorSpec(
            keys = setOf("oppo", "realme", "oneplus"),
            label = "OPPO / 一加 / realme",
            components = listOf(
                "com.oplus.safecenter/com.oplus.safecenter.permission.startup.StartupAppListActivity",
                "com.coloros.safecenter/com.coloros.safecenter.permission.startup.StartupAppListActivity",
                "com.oppo.safe/com.oppo.safe.permission.startup.StartupAppListActivity",
            ),
            actions = listOf("com.coloros.safecenter.permission.startup.StartupAppListActivity"),
            steps = "设置 → 应用 → 应用管理 → ADeona → 耗电管理选「允许完全后台行为」并允许自启动；最近任务中点 ADeona 卡片右上角菜单选锁定。",
        ),
        VendorSpec(
            keys = setOf("vivo", "iqoo"),
            label = "vivo / iQOO",
            components = listOf(
                "com.vivo.permissionmanager/com.vivo.permissionmanager.activity.BgStartUpManagerActivity",
                "com.iqoo.secure/com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity",
            ),
            actions = listOf("com.vivo.permissionmanager.activity.BgStartUpManagerActivity"),
            steps = "设置 → 应用与权限 → 权限管理 → 自启动 → 允许 ADeona；i管家 → 电池 → 后台高耗电 → 允许；最近任务中锁定卡片。",
        ),
        VendorSpec(
            keys = setOf("meizu"),
            label = "魅族",
            components = listOf("com.meizu.safe/com.meizu.safe.security.SmartManagerActivity"),
            actions = listOf(),
            steps = "手机管家 → 权限管理 → 后台管理 → ADeona 允许后台运行、允许自启动；最近任务中锁定卡片。",
        ),
        VendorSpec(
            keys = setOf("samsung"),
            label = "三星",
            components = listOf("com.samsung.android.lool/com.samsung.android.sm.ui.battery.BatteryActivity"),
            actions = listOf(),
            steps = "设置 → 电池 → 后台使用限制 → 从「已休眠的应用」移除 ADeona / 加入「永不休眠的应用」；最近任务中锁定卡片。",
        ),
        VendorSpec(
            keys = setOf("transsion", "tecno", "infinix", "itel"),
            label = "传音",
            components = listOf(),
            actions = listOf(),
            steps = "设置 → 应用 → ADeona → 电池/后台管理设为无限制，并允许自启动；最近任务中锁定卡片。",
        ),
    )

    private fun match(manufacturer: String, brand: String): VendorSpec? {
        val key = "$manufacturer $brand".lowercase()
        return specs.firstOrNull { spec -> spec.keys.any { key.contains(it) } }
    }

    /** 在设置页显示的、按当前厂商定制的操作指引。 */
    fun guide(
        manufacturer: String = Build.MANUFACTURER,
        brand: String = Build.BRAND,
    ): String {
        val spec = match(manufacturer, brand)
        return if (spec != null) {
            "${spec.label}：${spec.steps}"
        } else {
            "在系统设置 → 应用 → ADeona → 电池/后台管理中设为「无限制」并允许自启动；打开最近任务，长按或点 ADeona 卡片上的锁，防止一键清理杀掉。"
        }
    }

    /** 厂商中文名（未匹配时返回「当前系统」）。 */
    fun vendorLabel(
        manufacturer: String = Build.MANUFACTURER,
        brand: String = Build.BRAND,
    ): String = match(manufacturer, brand)?.label ?: "当前系统"

    /**
     * 打开本应用的自启动/后台管理页。依次尝试厂商组件、厂商 action、系统电池优化列表、
     * 应用详情。返回 true 表示至少一个页面成功拉起。
     */
    fun open(context: Context): Boolean {
        val appDetails = Intent(
            Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.fromParts("package", context.packageName, null),
        )
        val spec = match(Build.MANUFACTURER, Build.BRAND)
        val candidates = buildList {
            spec?.let { vendor ->
                vendor.components.forEach { flat ->
                    val parts = flat.split('/')
                    if (parts.size == 2) add(Intent().setComponent(ComponentName(parts[0], parts[1])))
                }
                vendor.actions.forEach { add(Intent(it)) }
            }
            add(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
            add(appDetails)
        }
        for (intent in candidates) {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            val resolvable = runCatching {
                context.packageManager.resolveActivity(intent, 0) != null
            }.getOrDefault(false)
            if (!resolvable) continue
            if (runCatching { context.startActivity(intent) }.isSuccess) return true
        }
        // 个别 ROM 对显式组件做了隐藏/不可解析处理，但 startActivity 仍可能成功。
        for (intent in candidates) {
            if (runCatching { context.startActivity(intent) }.isSuccess) return true
        }
        return false
    }
}
