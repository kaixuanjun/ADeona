package com.adeona.app.ui.util

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UploaderNameTest {

    @Test
    fun emptyInputShowsAnonymousPlaceholder() {
        val display = uploaderDisplayName("", focused = false)
        assertTrue(display.isPlaceholder)
        assertEquals("匿名", display.text)
    }

    @Test
    fun blankInputShowsAnonymousPlaceholderEvenWhenFocused() {
        val display = uploaderDisplayName("   \t\n ", focused = true)
        assertTrue(display.isPlaceholder)
        assertEquals("匿名", display.text)
    }

    @Test
    fun nicknameIsTrimmed() {
        val display = uploaderDisplayName("  ADeona 粉丝  ", focused = true)
        assertFalse(display.isPlaceholder)
        assertEquals("ADeona 粉丝", display.text)
    }

    @Test
    fun nicknameIsLimitedToMaxLength() {
        val display = uploaderDisplayName("  " + "昵".repeat(40) + "  ", focused = false)
        assertFalse(display.isPlaceholder)
        assertEquals(MAX_UPLOADER_LENGTH, display.text.length)
        assertEquals("昵".repeat(MAX_UPLOADER_LENGTH), display.text)
    }

    @Test
    fun focusedStateDoesNotChangeDisplayedText() {
        assertEquals(uploaderDisplayName("", focused = false), uploaderDisplayName("", focused = true))
        assertEquals(uploaderDisplayName("  Bob ", focused = false), uploaderDisplayName("  Bob ", focused = true))
    }

    @Test
    fun emojiNicknameIsTruncatedByCodePointsWithoutSplittingSurrogates() {
        val display = uploaderDisplayName("😀".repeat(40), focused = false)
        assertFalse(display.isPlaceholder)
        assertEquals(MAX_UPLOADER_LENGTH, display.text.codePointCount(0, display.text.length))
        assertEquals(MAX_UPLOADER_LENGTH * 2, display.text.length)
        assertEquals("😀".repeat(MAX_UPLOADER_LENGTH), display.text)
    }

    @Test
    fun controlCharactersAndLineSeparatorsAreStripped() {
        val display = uploaderDisplayName("A\nDe\u2028ona\t", focused = false)
        assertEquals("ADeona", display.text)
        assertFalse(display.isPlaceholder)
    }

    @Test
    fun whitespaceOnlyAfterControlStripIsAnonymous() {
        val display = uploaderDisplayName("\n\t\u2029 ", focused = true)
        assertTrue(display.isPlaceholder)
        assertEquals("匿名", display.text)
    }

    @Test
    fun limitInputKeepsInnerSpacesAndCountsCodePoints() {
        assertEquals("John Smith", limitUploaderInput("John Smith"))
        assertEquals("😀".repeat(MAX_UPLOADER_LENGTH), limitUploaderInput("😀".repeat(40)))
        assertEquals("AB", limitUploaderInput("A\r\nB"))
    }
}
