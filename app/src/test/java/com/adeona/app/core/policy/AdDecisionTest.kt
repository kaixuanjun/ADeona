package com.adeona.app.core.policy

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AdDecisionTest {

    @Test
    fun `threshold boundary blocks on equality`() {
        assertTrue(AdDecision.shouldBlock(0.78f, 0.78f))
        assertTrue(AdDecision.shouldBlock(0.7801f, 0.78f))
        assertFalse(AdDecision.shouldBlock(0.7799f, 0.78f))
    }

    @Test
    fun `slider range 050 to 095 behaves monotonically`() {
        val probabilities = listOf(0.0f, 0.49f, 0.5f, 0.71f, 0.8f, 0.95f, 1.0f)
        var blockedAtLow = 0
        var blockedAtHigh = 0
        for (p in probabilities) {
            if (AdDecision.shouldBlock(p, 0.50f)) blockedAtLow++
            if (AdDecision.shouldBlock(p, 0.95f)) blockedAtHigh++
        }
        assertEquals(5, blockedAtLow) // 0.5, 0.71, 0.8, 0.95, 1.0 (0.49 is below)
        assertEquals(2, blockedAtHigh) // 0.95 and 1.0
        assertTrue(blockedAtHigh <= blockedAtLow)
    }

    @Test
    fun `nan probability never blocks and nan threshold falls back to default`() {
        assertFalse(AdDecision.shouldBlock(Float.NaN, 0.5f))
        assertFalse(AdDecision.shouldBlock(Float.NaN, Float.NaN))
        assertEquals(0.75f, AdDecision.sanitizeThreshold(Float.NaN), 0f)
        assertTrue(AdDecision.shouldBlock(0.75f, Float.NaN))
        assertFalse(AdDecision.shouldBlock(0.74f, Float.NaN))
    }

    @Test
    fun `out of range threshold and probability are clamped`() {
        assertEquals(0f, AdDecision.sanitizeThreshold(-1f), 0f)
        assertEquals(1f, AdDecision.sanitizeThreshold(2f), 0f)
        assertTrue(AdDecision.shouldBlock(1.5f, 2f))
        assertTrue(AdDecision.shouldBlock(0.9f, -1f))
        assertFalse(AdDecision.shouldBlock(-0.5f, 0.5f))
    }

    @Test
    fun `zero threshold blocks any real probability`() {
        assertTrue(AdDecision.shouldBlock(0.0f, 0f))
        assertFalse(AdDecision.shouldBlock(0.0f, 0.01f))
        assertTrue(AdDecision.shouldBlock(1.0f, 1.0f))
    }
}
