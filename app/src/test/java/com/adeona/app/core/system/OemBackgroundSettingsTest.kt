package com.adeona.app.core.system

import org.junit.Assert.assertTrue
import org.junit.Test

class OemBackgroundSettingsTest {

    @Test
    fun matchesXiaomiFamilyCaseInsensitively() {
        assertTrue(OemBackgroundSettings.vendorLabel("Xiaomi", "Redmi") == "小米 / 红米")
        assertTrue(OemBackgroundSettings.guide("XIAOMI", "POCO").contains("自启动"))
        assertTrue(OemBackgroundSettings.guide("xiaomi", "xiaomi").contains("无限制"))
    }

    @Test
    fun matchesHonorBeforeHuaweiKey() {
        assertTrue(OemBackgroundSettings.vendorLabel("HONOR", "HONOR") == "荣耀")
        assertTrue(OemBackgroundSettings.guide("HUAWEI", "HUAWEI").contains("应用启动管理"))
    }

    @Test
    fun matchesOplusFamilyAndVivoFamily() {
        assertTrue(OemBackgroundSettings.vendorLabel("OPPO", "OnePlus") == "OPPO / 一加 / realme")
        assertTrue(OemBackgroundSettings.guide("realme", "realme").contains("允许完全后台行为"))
        assertTrue(OemBackgroundSettings.vendorLabel("vivo", "iQOO") == "vivo / iQOO")
        assertTrue(OemBackgroundSettings.guide("vivo", "vivo").contains("后台高耗电"))
    }

    @Test
    fun unknownVendorFallsBackToGenericGuide() {
        assertTrue(OemBackgroundSettings.vendorLabel("unknown", "unknown") == "当前系统")
        assertTrue(OemBackgroundSettings.guide("unknown", "unknown").contains("系统设置"))
        assertTrue(OemBackgroundSettings.guide("unknown", "unknown").contains("最近任务"))
    }
}
