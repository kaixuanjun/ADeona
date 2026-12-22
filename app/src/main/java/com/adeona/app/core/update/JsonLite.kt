package com.adeona.app.core.update

/**
 * 极简纯 Kotlin JSON 解析/序列化工具（无 Android / org.json 依赖，便于 JVM 单测与线程安全使用）。
 *
 * 仅覆盖本项目需要的能力：对象、数组、字符串（含转义与 \uXXXX 代理对）、数字（Long/Double）、布尔、null。
 * 解析失败抛 [JsonException]（带中文信息）；序列化使用 [quote] 生成合法 JSON 字符串字面量。
 */
internal object JsonLite {

    class JsonException(message: String) : Exception(message)

    /** 解析 JSON 文本为 Kotlin 值：Map<String, Any?> / List<Any?> / String / Long / Double / Boolean / null。 */
    fun parse(text: String): Any? {
        val parser = Parser(text)
        val value = parser.parseValue()
        parser.skipWs()
        if (!parser.atEnd()) throw JsonException("JSON 末尾存在多余内容")
        return value
    }

    @Suppress("UNCHECKED_CAST")
    fun parseObject(text: String): Map<String, Any?> {
        val v = parse(text)
        return v as? Map<String, Any?> ?: throw JsonException("JSON 顶层不是对象")
    }

    /** 生成 JSON 字符串字面量（含双引号），转义控制字符、引号、反斜杠与孤立代理项。 */
    fun quote(s: String): String {
        val sb = StringBuilder(s.length + 16)
        sb.append('"')
        var i = 0
        while (i < s.length) {
            val c = s[i]
            when (c) {
                '"' -> sb.append("\\\"")
                '\\' -> sb.append("\\\\")
                '\n' -> sb.append("\\n")
                '\r' -> sb.append("\\r")
                '\t' -> sb.append("\\t")
                '\b' -> sb.append("\\b")
                '\u000C' -> sb.append("\\f")
                else -> {
                    if (c.code < 0x20 || c.code == 0x7F) {
                        sb.append("\\u").append(c.code.toString(16).padStart(4, '0'))
                    } else if (Character.isHighSurrogate(c)) {
                        val next = if (i + 1 < s.length) s[i + 1] else '\u0000'
                        if (Character.isLowSurrogate(next)) {
                            sb.append(c).append(next)
                            i++
                        } else {
                            sb.append("\\u").append(c.code.toString(16).padStart(4, '0'))
                        }
                    } else if (Character.isLowSurrogate(c)) {
                        sb.append("\\u").append(c.code.toString(16).padStart(4, '0'))
                    } else {
                        sb.append(c)
                    }
                }
            }
            i++
        }
        sb.append('"')
        return sb.toString()
    }

    private class Parser(private val s: String) {
        private var i = 0
        private val n = s.length

        fun atEnd(): Boolean = i >= n

        fun skipWs() {
            while (i < n) {
                val c = s[i]
                if (c == ' ' || c == '\t' || c == '\n' || c == '\r') i++ else break
            }
        }

        fun parseValue(): Any? {
            skipWs()
            if (i >= n) throw JsonException("JSON 提前结束")
            return when (s[i]) {
                '{' -> parseObjectValue()
                '[' -> parseArrayValue()
                '"' -> parseString()
                't', 'f' -> parseBoolean()
                'n' -> parseNull()
                else -> parseNumber()
            }
        }

        private fun parseObjectValue(): Map<String, Any?> {
            i++ // {
            val map = LinkedHashMap<String, Any?>()
            skipWs()
            if (i < n && s[i] == '}') {
                i++
                return map
            }
            while (true) {
                skipWs()
                if (i >= n || s[i] != '"') throw JsonException("JSON 对象键必须是字符串")
                val key = parseString()
                skipWs()
                if (i >= n || s[i] != ':') throw JsonException("JSON 对象缺少冒号")
                i++
                val value = parseValue()
                map[key] = value
                skipWs()
                if (i >= n) throw JsonException("JSON 对象未闭合")
                when (s[i]) {
                    ',' -> i++
                    '}' -> {
                        i++
                        return map
                    }
                    else -> throw JsonException("JSON 对象分隔符非法")
                }
            }
        }

        private fun parseArrayValue(): List<Any?> {
            i++ // [
            val list = ArrayList<Any?>()
            skipWs()
            if (i < n && s[i] == ']') {
                i++
                return list
            }
            while (true) {
                list.add(parseValue())
                skipWs()
                if (i >= n) throw JsonException("JSON 数组未闭合")
                when (s[i]) {
                    ',' -> i++
                    ']' -> {
                        i++
                        return list
                    }
                    else -> throw JsonException("JSON 数组分隔符非法")
                }
            }
        }

        private fun parseString(): String {
            i++ // opening quote
            val sb = StringBuilder()
            while (i < n) {
                val c = s[i]
                when {
                    c == '"' -> {
                        i++
                        return sb.toString()
                    }
                    c == '\\' -> {
                        i++
                        if (i >= n) throw JsonException("JSON 字符串转义不完整")
                        when (val e = s[i]) {
                            '"' -> sb.append('"')
                            '\\' -> sb.append('\\')
                            '/' -> sb.append('/')
                            'b' -> sb.append('\b')
                            'f' -> sb.append('\u000C')
                            'n' -> sb.append('\n')
                            'r' -> sb.append('\r')
                            't' -> sb.append('\t')
                            'u' -> {
                                if (i + 4 >= n) throw JsonException("JSON \\u 转义不完整")
                                val hex = s.substring(i + 1, i + 5)
                                val code = hex.toIntOrNull(16) ?: throw JsonException("JSON \\u 转义非法")
                                sb.append(code.toChar())
                                i += 4
                            }
                            else -> throw JsonException("JSON 字符串转义非法: $e")
                        }
                        i++
                    }
                    c.code < 0x20 -> throw JsonException("JSON 字符串包含未转义控制字符")
                    else -> {
                        sb.append(c)
                        i++
                    }
                }
            }
            throw JsonException("JSON 字符串未闭合")
        }

        private fun parseBoolean(): Boolean {
            return when {
                s.startsWith("true", i) -> {
                    i += 4
                    true
                }
                s.startsWith("false", i) -> {
                    i += 5
                    false
                }
                else -> throw JsonException("JSON 布尔值非法")
            }
        }

        private fun parseNull(): Any? {
            if (!s.startsWith("null", i)) throw JsonException("JSON 字面量非法")
            i += 4
            return null
        }

        private fun parseNumber(): Any {
            val start = i
            if (i < n && s[i] == '-') i++
            while (i < n && s[i] in '0'..'9') i++
            var isFloat = false
            if (i < n && s[i] == '.') {
                isFloat = true
                i++
                while (i < n && s[i] in '0'..'9') i++
            }
            if (i < n && (s[i] == 'e' || s[i] == 'E')) {
                isFloat = true
                i++
                if (i < n && (s[i] == '+' || s[i] == '-')) i++
                while (i < n && s[i] in '0'..'9') i++
            }
            val token = s.substring(start, i)
            if (token.isEmpty() || token == "-") throw JsonException("JSON 数字非法")
            if (!isFloat) {
                val l = token.toLongOrNull()
                if (l != null) return l
            }
            return token.toDoubleOrNull() ?: throw JsonException("JSON 数字非法")
        }
    }
}
