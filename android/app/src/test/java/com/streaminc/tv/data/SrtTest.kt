package com.streaminc.tv.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SrtTest {
    private val sample = "﻿1\r\n00:00:01,500 --> 00:00:03,000\r\n<i>Ușurel, băiete.</i>\r\n\r\n" +
        "2\n00:00:02.800 --> 00:00:05,000\n{\\an8}Line one\nline <b>two</b>\n\n3\nbroken block\n\n" +
        "4\n01:02:03,004 --> 01:02:04,000\nLate\n"

    @Test fun parses_cues_tags_and_italics() {
        val cues = Srt.parse(sample)
        assertEquals(3, cues.size)
        assertEquals(1500L, cues[0].startMs)
        assertTrue(cues[0].italic)
        assertEquals("Ușurel, băiete.", cues[0].text)
        assertEquals("Line one\nline two", cues[1].text)
        assertEquals(3_723_004L, cues[2].startMs)
    }

    @Test fun finds_visible_cues_including_overlaps() {
        val cues = Srt.parse(sample)
        assertEquals(emptyList<Cue>(), Srt.at(cues, 1000))
        assertEquals(listOf("Ușurel, băiete."), Srt.at(cues, 2000).map { it.text })
        assertEquals(2, Srt.at(cues, 2900).size)
        assertEquals(listOf("Late"), Srt.at(cues, 3_723_500).map { it.text })
        assertEquals(emptyList<Cue>(), Srt.at(cues, 9_999_999))
    }
}
