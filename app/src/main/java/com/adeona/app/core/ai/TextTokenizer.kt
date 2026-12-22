package com.adeona.app.core.ai

import java.text.Normalizer
import java.util.Locale

/**
 * Text normalization and tokenization, exactly matching docs/CONTRACTS.md section 1.4.
 *
 * Pipeline:
 *  1. NFKC normalize
 *  2. lowercase with Locale.ROOT
 *  3. collapse all whitespace runs to a single space and trim
 *  4. URL regex (Python `\b` word semantics) -> " <url> "
 *  5. 4+ digit runs (Unicode decimal digits) -> " <num> "
 *  6. split on spaces; exact pieces "<url>"/"<num>" become special tokens,
 *     everything else is split into Unicode code points
 *  7. lookup token -> id (missing -> <unk>=1), truncate to maxLength, pad with 0
 */
class TextTokenizer(
    tokens: List<String>,
    val maxLength: Int = DEFAULT_MAX_LENGTH
) {
    private val tokenToId: Map<String, Long>
    val vocabSize: Int

    init {
        require(maxLength > 0) { "maxLength must be positive" }
        val map = HashMap<String, Long>(tokens.size * 2)
        tokens.forEachIndexed { index, token ->
            if (!map.containsKey(token)) map[token] = index.toLong()
        }
        tokenToId = map
        vocabSize = tokens.size
    }

    fun idOf(token: String): Long = tokenToId[token] ?: UNK_ID

    fun encode(text: String): LongArray = encodeNormalized(normalize(text))

    fun encodeNormalized(normalized: String): LongArray {
        val pieces = splitNormalized(normalized, maxLength)
        val ids = LongArray(maxLength) // zero-filled == <pad>
        for (i in pieces.indices) {
            ids[i] = idOf(pieces[i])
        }
        return ids
    }

    fun tokenize(text: String): List<String> = splitNormalized(normalize(text), Int.MAX_VALUE)

    fun splitNormalized(normalized: String, limit: Int = Int.MAX_VALUE): List<String> {
        val out = ArrayList<String>(minOf(limit, 64).coerceAtLeast(0))
        val n = normalized.length
        var i = 0
        while (i < n && out.size < limit) {
            var j = normalized.indexOf(' ', i)
            if (j < 0) j = n
            if (j > i) {
                val piece = normalized.substring(i, j)
                if (piece == TOKEN_URL || piece == TOKEN_NUM) {
                    out.add(piece)
                } else {
                    var k = i
                    while (k < j && out.size < limit) {
                        val cp = normalized.codePointAt(k)
                        val cc = Character.charCount(cp)
                        out.add(normalized.substring(k, k + cc))
                        k += cc
                    }
                }
            }
            i = j + 1
        }
        return out
    }

    companion object {
        const val DEFAULT_MAX_LENGTH = 160
        const val PAD_ID = 0L
        const val UNK_ID = 1L
        const val URL_ID = 2L
        const val NUM_ID = 3L
        const val TOKEN_PAD = "<pad>"
        const val TOKEN_UNK = "<unk>"
        const val TOKEN_URL = "<url>"
        const val TOKEN_NUM = "<num>"

        fun normalize(text: String): String {
            if (text.isEmpty()) return ""
            val nfkc = Normalizer.normalize(text, Normalizer.Form.NFKC)
            val lower = nfkc.lowercase(Locale.ROOT)
            val collapsed = collapseWhitespace(lower)
            if (collapsed.isEmpty()) return ""
            val withUrl = replaceUrls(collapsed)
            return replaceNumbers(withUrl)
        }

        /**
         * Python `re.sub(r"\d{4,}", " <num> ", s)` with Unicode `\d` == Unicode decimal
         * digit class Nd (final lead ruling: Python default Unicode semantics).
         *
         * Hand-scanned on purpose: Android's java.util.regex rejects the `(?U)` flag
         * (`PatternSyntaxException` on API 34, P0 on-device), and `\p{Nd}` support is not
         * uniform across devices. `Character.isDigit(cp)` is true exactly for Nd code points
         * on both the JVM and Android (ICU). Runs shorter than 4 digits are kept verbatim
         * (same as the regex: remaining digits are tokenized individually).
         */
        private fun replaceNumbers(s: String): String {
            val n = s.length
            val sb = StringBuilder(n + 16)
            var i = 0
            while (i < n) {
                val cp = s.codePointAt(i)
                if (Character.isDigit(cp)) {
                    var j = i
                    var count = 0
                    while (j < n) {
                        val c = s.codePointAt(j)
                        if (!Character.isDigit(c)) break
                        count++
                        j += Character.charCount(c)
                    }
                    if (count >= 4) {
                        sb.append(' ').append(TOKEN_NUM).append(' ')
                    } else {
                        sb.append(s, i, j)
                    }
                    i = j
                } else {
                    sb.appendCodePoint(cp)
                    i += Character.charCount(cp)
                }
            }
            return sb.toString()
        }

        private fun collapseWhitespace(s: String): String {
            val sb = StringBuilder(s.length)
            var pendingSpace = false
            var i = 0
            val n = s.length
            while (i < n) {
                val cp = s.codePointAt(i)
                if (isWhitespaceCodePoint(cp)) {
                    if (sb.isNotEmpty()) pendingSpace = true
                } else {
                    if (pendingSpace) {
                        sb.append(' ')
                        pendingSpace = false
                    }
                    sb.appendCodePoint(cp)
                }
                i += Character.charCount(cp)
            }
            return sb.toString()
        }

        /** Python `\s`: Unicode White_Space (Java isWhitespace/isSpaceChar) + U+0085 NEL. */
        private fun isWhitespaceCodePoint(cp: Int): Boolean =
            Character.isWhitespace(cp) || Character.isSpaceChar(cp) || cp == 0x85

        /**
         * Python default-Unicode `\w`: alphanumeric `str.isalnum()` (letters, Nd/Nl/No) or underscore.
         * `\b` is therefore a Unicode boundary: CJK adjacent to a URL prefix is a word char,
         * so "访问https://x" has no boundary before `h` and the URL is NOT replaced.
         * (Final lead ruling; supersedes the brief ASCII experiment.)
         */
        private fun isWordCodePoint(cp: Int): Boolean {
            if (cp == '_'.code) return true
            if (Character.isLetterOrDigit(cp)) return true
            return when (Character.getType(cp)) {
                Character.LETTER_NUMBER.toInt(), Character.OTHER_NUMBER.toInt() -> true
                else -> false
            }
        }

        /**
         * Python `re.sub(r"\b(?:https?://|www\.)\S+", " <url> ", s)` semantics on the
         * already-lowercased, whitespace-collapsed string (all whitespace is single ' '
         * by this point, so `\S` means "not ' '"). Unicode `\b` is evaluated explicitly
         * (final lead ruling: Python default Unicode semantics).
         */
        private fun replaceUrls(s: String): String {
            val n = s.length
            val sb = StringBuilder(n + 16)
            var i = 0
            while (i < n) {
                val end = matchUrlAt(s, i, n)
                if (end > i) {
                    sb.append(' ').append(TOKEN_URL).append(' ')
                    i = end
                } else {
                    val cp = s.codePointAt(i)
                    sb.appendCodePoint(cp)
                    i += Character.charCount(cp)
                }
            }
            return sb.toString()
        }

        /** Returns the exclusive end index of the URL match starting at [start], or -1. */
        private fun matchUrlAt(s: String, start: Int, n: Int): Int {
            // Python \b is zero-width: word(prev) != word(cur)
            val prevWord = start > 0 && isWordCodePoint(s.codePointBefore(start))
            val curWord = isWordCodePoint(s.codePointAt(start))
            if (prevWord == curWord) return -1
            val prefixLen = when {
                s.startsWith("https://", start) -> 8
                s.startsWith("http://", start) -> 7
                s.startsWith("www.", start) -> 4
                else -> return -1
            }
            var j = start + prefixLen
            val bodyStart = j
            while (j < n && s[j] != ' ') j++
            if (j == bodyStart) return -1 // \S+ needs at least one char
            return j
        }
    }
}
