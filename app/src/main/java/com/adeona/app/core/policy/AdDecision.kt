package com.adeona.app.core.policy

import java.text.Normalizer
import java.util.Locale

/**
 * Pure decision helper for the classification threshold (docs/CONTRACTS.md section 2.7).
 *
 * The listener service blocks when `adProbability >= threshold`. This object keeps the
 * comparison in one JVM-testable place:
 *  - NaN probability never blocks (fail-open);
 *  - NaN / out-of-range threshold is repaired to the contract default [DEFAULT_THRESHOLD];
 *  - equality blocks (`>=`), matching the contract.
 */
object AdDecision {

    const val DEFAULT_THRESHOLD: Float = 0.75f
    const val MIN_THRESHOLD: Float = 0.0f
    const val MAX_THRESHOLD: Float = 1.0f

    /** Sanitizes a user threshold: NaN -> default, then clamps into [0, 1]. */
    fun sanitizeThreshold(threshold: Float): Float {
        if (threshold.isNaN()) return DEFAULT_THRESHOLD
        return threshold.coerceIn(MIN_THRESHOLD, MAX_THRESHOLD)
    }

    /** True when [adProbability] reaches [threshold]; NaN probabilities never block. */
    fun shouldBlock(adProbability: Float, threshold: Float): Boolean {
        if (adProbability.isNaN()) return false
        val t = sanitizeThreshold(threshold)
        val p = adProbability.coerceIn(0f, 1f)
        return p >= t
    }
}
