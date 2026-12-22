package com.adeona.app.qa

import com.adeona.app.core.ai.TextTokenizer
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Independent QA contract tests for TextTokenizer (docs/CONTRACTS.md 1.4).
 *
 * Expected token sequences were produced by the Python reference tokenizer in
 * scripts/qa/verify_model.py (Python str iteration = Unicode code points,
 * re.sub URL/NUM rules, NFKC + lower + whitespace collapse).
 */
class TextTokenizerQaTest {

    private val tokens = listOf(
        "<pad>", "<unk>", "<url>", "<num>",
        "a", "b", "c", "d",
        "广", "告", "😀", "看", "吧",
        "w", "x", "m", "h", "t", "p", "s", "o", "1", "2", "3", ".",
        "订", "购", "个", "l", "n", "e", "r"
    )
    private val tokenizer = TextTokenizer(tokens)

    private fun pieces(text: String) = tokenizer.tokenize(text)

    @Test fun fullwidthAndCaseFolded() {
        assertEquals(listOf("a", "b"), pieces("  ＡＢ  "))
    }

    @Test fun urlBecomesSpecialToken() {
        assertEquals(listOf("看", "<url>", "吧"), pieces("看 www.Example.com/x 吧"))
        assertEquals(listOf("<url>"), pieces("http://a"))
        assertEquals(listOf("<url>"), pieces("www.a"))
    }

    @Test fun urlBoundaryFollowsPythonWordBoundary() {
        // CJK character before "www." is a word char in Python, so \b does not match.
        assertEquals(
            listOf("看", "w", "w", "w", ".", "x", ".", "c", "o", "m"),
            pieces("看www.x.com")
        )
        // "www." with nothing after it cannot satisfy \S+.
        assertEquals(listOf("w", "w", "w", "."), pieces("www."))
    }

    @Test fun shortDigitRunsAreNotSpecial() {
        assertEquals(listOf("订", "购", "1", "2", "个"), pieces("订购 12 个"))
    }

    @Test fun longDigitRunBecomesNum() {
        assertEquals(listOf("<num>"), pieces("１２３４"))
        assertEquals(
            listOf("a", "<url>", "<num>", "<num>"),
            pieces("a https://x.com/abc 12345 6789")
        )
        assertEquals(
            listOf("c", "a", "l", "l", "<num>", "n", "o", "w"),
            pieces("Call 13800138000 now")
        )
    }

    @Test fun unicodeWhitespaceCollapsedIncludingNbspAndNel() {
        assertEquals(listOf("a", "b"), pieces("a\u00A0\u0085b"))
        assertEquals("", TextTokenizer.normalize("\t\n \u3000"))
    }

    @Test fun emojiIsOneCodePointToken() {
        assertEquals(listOf("😀"), pieces("😀"))
    }

    @Test fun unknownCodePointMapsToUnkAndPaddingIsZero() {
        val ids = tokenizer.encode("😀")
        assertEquals(160, ids.size)
        assertEquals(tokens.indexOf("😀").toLong(), ids[0])
        for (i in 1 until ids.size) assertEquals(0L, ids[i])
        assertEquals(1L, tokenizer.encode("龘")[0])
    }

    @Test fun emptyInputIsAllPad() {
        val ids = tokenizer.encode("")
        assertEquals(160, ids.size)
        assertTrue(ids.all { it == 0L })
    }

    @Test fun truncatesToMaxLength() {
        val small = TextTokenizer(listOf("<pad>", "<unk>", "<url>", "<num>", "a", "b", "c", "d"), maxLength = 3)
        assertArrayEquals(longArrayOf(4, 5, 6), small.encode("abcd"))
        assertEquals(3, small.encode("a b c d").size)
    }

    @Test fun vocabSizeAndFirstOccurrenceWins() {
        val dup = TextTokenizer(listOf("<pad>", "<unk>", "<url>", "<num>", "a", "a", "b"), maxLength = 2)
        assertEquals(7, dup.vocabSize)
        assertEquals(4L, dup.idOf("a"))
        assertArrayEquals(longArrayOf(4, 6), dup.encode("ab"))
    }
}
