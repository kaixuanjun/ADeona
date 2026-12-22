package com.adeona.app.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.ui.graphics.Color

// ---------------------------------------------------------------------------
// AI-Native 设计令牌（浅色）
// Primary #7C3AED · Secondary #6366F1 · Accent #EC4899
// Background #FAF5FF · Foreground #0F172A · Card #FFFFFF
// Muted #F7F3FD · Border #EFE7FC · Destructive #DC2626
// ---------------------------------------------------------------------------
internal val LightPrimary = Color(0xFF7C3AED)
internal val LightOnPrimary = Color(0xFFFFFFFF)
internal val LightPrimaryContainer = Color(0xFFEDE4FF)
internal val LightOnPrimaryContainer = Color(0xFF2E1065)
internal val LightInversePrimary = Color(0xFFC4B5FD)

internal val LightSecondary = Color(0xFF6366F1)
internal val LightOnSecondary = Color(0xFFFFFFFF)
internal val LightSecondaryContainer = Color(0xFFE0E7FF)
internal val LightOnSecondaryContainer = Color(0xFF1E1B4B)

internal val LightTertiary = Color(0xFFEC4899)
internal val LightOnTertiary = Color(0xFFFFFFFF)
internal val LightTertiaryContainer = Color(0xFFFCE7F3)
internal val LightOnTertiaryContainer = Color(0xFF831843)

internal val LightBackground = Color(0xFFFAF5FF)
internal val LightOnBackground = Color(0xFF0F172A)
internal val LightSurface = Color(0xFFFFFFFF)
internal val LightOnSurface = Color(0xFF0F172A)
internal val LightSurfaceVariant = Color(0xFFF7F3FD)
internal val LightOnSurfaceVariant = Color(0xFF57506B)
internal val LightSurfaceTint = Color(0xFF7C3AED)
internal val LightInverseSurface = Color(0xFF1E1B2E)
internal val LightInverseOnSurface = Color(0xFFF5F3FF)

internal val LightError = Color(0xFFDC2626)
internal val LightOnError = Color(0xFFFFFFFF)
internal val LightErrorContainer = Color(0xFFFEE2E2)
internal val LightOnErrorContainer = Color(0xFF7F1D1D)

internal val LightOutline = Color(0xFF8A7BB0)
internal val LightOutlineVariant = Color(0xFFEFE7FC)
internal val LightSurfaceBright = Color(0xFFFFFFFF)
internal val LightSurfaceDim = Color(0xFFEFE9FA)
internal val LightSurfaceContainerLowest = Color(0xFFFFFFFF)
internal val LightSurfaceContainerLow = Color(0xFFFDFBFF)
internal val LightSurfaceContainer = Color(0xFFF7F3FD)
internal val LightSurfaceContainerHigh = Color(0xFFF3EDFB)
internal val LightSurfaceContainerHighest = Color(0xFFEFE7FC)

// ---------------------------------------------------------------------------
// AI-Native 设计令牌（深色，独立配色，正文对比度 >= 4.5:1）
// ---------------------------------------------------------------------------
internal val DarkPrimary = Color(0xFFB9A3FF)
internal val DarkOnPrimary = Color(0xFF2A0B6B)
internal val DarkPrimaryContainer = Color(0xFF3B2A73)
internal val DarkOnPrimaryContainer = Color(0xFFE9DEFF)
internal val DarkInversePrimary = Color(0xFF7C3AED)

internal val DarkSecondary = Color(0xFFA5B4FC)
internal val DarkOnSecondary = Color(0xFF1E1B4B)
internal val DarkSecondaryContainer = Color(0xFF2E2F6B)
internal val DarkOnSecondaryContainer = Color(0xFFE0E7FF)

internal val DarkTertiary = Color(0xFFF9A8D4)
internal val DarkOnTertiary = Color(0xFF500724)
internal val DarkTertiaryContainer = Color(0xFF6B2148)
internal val DarkOnTertiaryContainer = Color(0xFFFCE7F3)

internal val DarkBackground = Color(0xFF0E0B1A)
internal val DarkOnBackground = Color(0xFFF1ECFA)
internal val DarkSurface = Color(0xFF151126)
internal val DarkOnSurface = Color(0xFFF1ECFA)
internal val DarkSurfaceVariant = Color(0xFF221C36)
internal val DarkOnSurfaceVariant = Color(0xFFC9C1DE)
internal val DarkSurfaceTint = Color(0xFFB9A3FF)
internal val DarkInverseSurface = Color(0xFFF1ECFA)
internal val DarkInverseOnSurface = Color(0xFF1E1B2E)

internal val DarkError = Color(0xFFFF9B9B)
internal val DarkOnError = Color(0xFF5C0011)
internal val DarkErrorContainer = Color(0xFF4A1420)
internal val DarkOnErrorContainer = Color(0xFFFFDAD6)

internal val DarkOutline = Color(0xFF8B7FA8)
internal val DarkOutlineVariant = Color(0xFF3A3154)
internal val DarkSurfaceBright = Color(0xFF2D2546)
internal val DarkSurfaceDim = Color(0xFF0E0B1A)
internal val DarkSurfaceContainerLowest = Color(0xFF0B0816)
internal val DarkSurfaceContainerLow = Color(0xFF1A152D)
internal val DarkSurfaceContainer = Color(0xFF1F1934)
internal val DarkSurfaceContainerHigh = Color(0xFF292142)
internal val DarkSurfaceContainerHighest = Color(0xFF332A50)

/**
 * 语义扩展色：主视觉渐变、成功/警示状态。浅色与深色各有一套，保证对比度。
 */
@Immutable
data class BrandColors(
    val heroStart: Color,
    val heroMid: Color,
    val heroEnd: Color,
    val onHero: Color,
    val onHeroMuted: Color,
    val success: Color,
    val onSuccess: Color,
    val successContainer: Color,
    val onSuccessContainer: Color,
    val warning: Color,
    val warningContainer: Color,
    val onWarningContainer: Color,
)

internal val LightBrandColors = BrandColors(
    heroStart = Color(0xFF7C3AED),
    heroMid = Color(0xFF6A46E6),
    heroEnd = Color(0xFF4F46E5),
    onHero = Color(0xFFFFFFFF),
    onHeroMuted = Color(0xFFEDE9FE),
    success = Color(0xFF15803D),
    onSuccess = Color(0xFFFFFFFF),
    successContainer = Color(0xFFDCFCE7),
    onSuccessContainer = Color(0xFF14532D),
    warning = Color(0xFF92400E),
    warningContainer = Color(0xFFFEF3C7),
    onWarningContainer = Color(0xFF78350F),
)

internal val DarkBrandColors = BrandColors(
    heroStart = Color(0xFF5B21B6),
    heroMid = Color(0xFF4C2FBF),
    heroEnd = Color(0xFF3730A3),
    onHero = Color(0xFFFFFFFF),
    onHeroMuted = Color(0xFFE0E7FF),
    success = Color(0xFF86EFAC),
    onSuccess = Color(0xFF052E16),
    successContainer = Color(0xFF123B24),
    onSuccessContainer = Color(0xFFBBF7D0),
    warning = Color(0xFFFCD34D),
    warningContainer = Color(0xFF46320B),
    onWarningContainer = Color(0xFFFDE68A),
)
