package com.streaminc.tv.data

/**
 * Subtitle lists grouped by language: your language first (Romanian by default), English second, then the
 * others by name. Inside a language the bridge's order stays (best match for your file first).
 */
object SubtitleOrder {
    fun preferred(prefs: Prefs): List<String> =
        listOf(prefs.subtitleLanguage.ifBlank { "ro" }, "ro", "en").distinct()

    fun grouped(list: List<SubtitleOption>, preferred: List<String>): List<Pair<String, List<SubtitleOption>>> {
        fun rank(lang: String) = preferred.indexOf(lang).let { if (it < 0) preferred.size else it }
        return list.groupBy { it.lang }.entries
            .sortedWith(compareBy({ rank(it.key) }, { (it.value.first().langName.ifBlank { it.key }).lowercase() }))
            .map { (lang, items) -> (items.first().langName.ifBlank { lang }) to items }
    }
}
