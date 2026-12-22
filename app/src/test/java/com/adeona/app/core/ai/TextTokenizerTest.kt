package com.adeona.app.core.ai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class TextTokenizerTest {

    private val vocab = listOf(
        "<pad>", "<unk>", "<url>", "<num>",
        "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m",
        "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z",
        "0", "1", "2", "3", "4", "5", "6", "7", "8", "9",
        ".", ",", ":", "/", "?", "=", "&", "-", "_", "%", "$", "¥", "+", "|",
        "@", "#", "!", "'", "\"", "(", ")", "[", "]", "{", "}", "*", "~", "`", ";", "<", ">",
        "访", "问", "领", "取", "优", "惠", "订", "单", "已", "发", "货", "短", "号", "长",
        "验", "证", "码", "分", "钟", "内", "有", "效", "测", "试", "和", "价", "起", "立", "减", "元",
        "İ", "i", "̇", "ı", "s", "u", "◌", "2", "0", "ر", "ق", "م", "١", "٢", "٣", "٤", "٥",
        "😀", "🔥", "空", "格", "😀", "🔥", "e", "m", "o", "j", "i", "测", "试",
        "点", "击", "击点"
    ).distinct()

    private val tokenizer = TextTokenizer(vocab, 160)

    @Test
    fun `normalizes urls and numbers per contract`() {
        assertEquals(
            listOf("访", "问", "h", "t", "t", "p", "s", ":", "/", "/", "e", "x", "a", "m", "p", "l", "e", ".", "c", "o", "m", "/", "a", "b", "c", "领", "取"),
            tokenizer.tokenize("访问https://example.com/abc领取")
        )
        assertEquals(
            listOf("访", "问", "<url>", "领", "取", "优", "惠"),
            tokenizer.tokenize("访问 https://example.com/a?b=1 领取优惠")
        )
        assertEquals(listOf("<url>"), tokenizer.tokenize("https://x.com，领券"))
        assertEquals(listOf("<url>"), tokenizer.tokenize("www.example.com/path"))
        assertEquals(listOf("<url>"), tokenizer.tokenize("HTTP://X.COM/A"))
        assertEquals(listOf("x", "<url>", "<url>"), tokenizer.tokenize("x https://a.com https://b.com"))
        assertEquals(listOf("<url>", "和", "<url>"), tokenizer.tokenize("www.a.com/x 和 http://b.cn/y"))
    }

    @Test
    fun `cjk adjacent url is not replaced under unicode word boundary`() {
        // Final lead ruling: Python default Unicode \b. '击' is a Unicode word char and
        // 'h' is a word char, so there is NO boundary before "https://": no <url> token.
        assertEquals(
            listOf("点", "击", "h", "t", "t", "p", "s", ":", "/", "/", "x"),
            tokenizer.tokenize("点击https://x")
        )
        // Same for CJK digits (Unicode \d): Arabic-Indic 4-digit run IS replaced.
        assertEquals(listOf("订", "单", "<num>"), tokenizer.tokenize("订单١٢٣٤"))
    }

    @Test
    fun `full width and digits normalization`() {
        assertEquals(listOf("a", "b", "c", "<num>"), tokenizer.tokenize("ＡＢＣ１２３４"))
        assertEquals(listOf("订", "单", "<num>", "已", "发", "货"), tokenizer.tokenize("订单12345已发货"))
        assertEquals(listOf("短", "号", "<num>", "长", "号", "1", "2", "3"), tokenizer.tokenize("短号1234长号123"))
        assertEquals(listOf("验", "证", "码", "<num>", ",", "5", "分", "钟", "内", "有", "效"), tokenizer.tokenize("验证码 123456，5分钟内有效"))
        assertEquals(listOf("<num>", "2", "0"), tokenizer.tokenize("①②③④ ⑳"))
        assertEquals(listOf("优", "惠", "价", "¥", "9", "9", ".", "9", "起", "立", "减", "<num>", "元"), tokenizer.tokenize("优惠价￥99.9起 立减2000元"))
    }

    @Test
    fun `unicode code points and whitespace`() {
        assertEquals(listOf("😀", "🔥", "e", "m", "o", "j", "i", "测", "试"), tokenizer.tokenize("😀🔥 emoji测试"))
        assertEquals(listOf("空", "格"), tokenizer.tokenize("  空\u00A0\t格  "))
        assertEquals(emptyList<String>(), tokenizer.tokenize("   \n\t "))
    }

    @Test
    fun `encodes with pad and truncation`() {
        val ids = tokenizer.encode("访问 https://example.com")
        assertEquals(160, ids.size)
        assertEquals(tokenizer.idOf("访"), ids[0])
        assertEquals(tokenizer.idOf("问"), ids[1])
        assertEquals(2L, ids[2]) // <url>
        assertEquals(0L, ids[3])
        for (i in 4 until ids.size) assertEquals(0L, ids[i])

        val long = "a".repeat(300)
        val truncated = tokenizer.encode(long)
        assertEquals(160, truncated.size)
        assertFalse(truncated.contains(0L))
    }

    @Test
    fun `unknown token maps to unk id`() {
        val tiny = TextTokenizer(listOf("<pad>", "<unk>", "<url>", "<num>", "o", "k"), 8)
        val ids = tiny.encode("ok?未知")
        assertEquals(4L, ids[0])
        assertEquals(5L, ids[1])
        assertEquals(1L, ids[2])
        assertEquals(1L, ids[3])
        assertEquals(1L, ids[4])
        assertEquals(0L, ids[5])
        assertEquals(8, ids.size)
    }

    @Test
    fun `empty input yields all pad`() {
        val ids = tokenizer.encode("")
        assertTrue(ids.all { it == 0L })
    }
}
