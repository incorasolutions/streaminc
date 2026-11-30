package com.streaminc.tv.data

/** One subtitle line on screen from [startMs] to [endMs]. `italic` when the whole cue was in <i>…</i>. */
data class Cue(val startMs: Long, val endMs: Long, val text: String, val italic: Boolean = false)

/** Small, forgiving SubRip (.srt) reader: online subtitles are drawn by the app itself. */
object Srt {
    private val time = Regex("""(\d{1,2}):(\d{1,2}):(\d{1,2})[,.](\d{1,3})""")
    private val tags = Regex("""<[^>]+>|\{\\[^}]*\}""")

    fun parse(raw: String): List<Cue> {
        val text = raw.removePrefix("\uFEFF").replace("\r\n", "\n").replace('\r', '\n')
        val cues = ArrayList<Cue>()
        for (block in text.split(Regex("\n\\s*\n"))) {
            val lines = block.trim('\n').lines()
            val ti = lines.indexOfFirst { "-->" in it }
            if (ti < 0) continue
            val parts = lines[ti].split("-->").map { it.trim() }
            if (parts.size < 2) continue
            val start = ms(parts[0]) ?: continue
            val end = ms(parts[1]) ?: continue
            val body = lines.drop(ti + 1).joinToString("\n").trim()
            if (body.isEmpty()) continue
            val italic = body.startsWith("<i>", ignoreCase = true) && body.endsWith("</i>", ignoreCase = true)
            cues += Cue(start, maxOf(end, start + 300), body.replace(tags, "").trim(), italic)
        }
        cues.sortBy { it.startMs }
        return cues
    }

    private fun ms(s: String): Long? {
        val m = time.find(s) ?: return null
        val (h, mi, se, f) = m.destructured
        val frac = f.padEnd(3, '0').take(3).toLong()
        return ((h.toLong() * 60 + mi.toLong()) * 60 + se.toLong()) * 1000 + frac
    }

    /** Cues visible at [positionMs] (usually 0 or 1, overlapping cues are stacked). */
    fun at(cues: List<Cue>, positionMs: Long): List<Cue> {
        if (cues.isEmpty()) return emptyList()
        // Binary search for the last cue starting at or before the position, then look back a little.
        var lo = 0
        var hi = cues.size - 1
        var idx = -1
        while (lo <= hi) {
            val mid = (lo + hi) ushr 1
            if (cues[mid].startMs <= positionMs) { idx = mid; lo = mid + 1 } else hi = mid - 1
        }
        if (idx < 0) return emptyList()
        val out = ArrayList<Cue>(2)
        var i = idx
        while (i >= 0 && i >= idx - 5) {
            val c = cues[i]
            if (positionMs < c.endMs) out.add(0, c)
            i--
        }
        return out
    }
}
