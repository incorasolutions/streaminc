package com.streaminc.tablet

import androidx.media3.common.C
import androidx.media3.common.Format
import androidx.media3.common.MimeTypes
import androidx.media3.common.TrackGroup
import androidx.media3.common.TrackSelectionParameters
import androidx.media3.common.Tracks
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

/** Live TV subtitles: the CC menu lists the channel's DVB subtitles and captions; the choice follows to other channels. */
@RunWith(RobolectricTestRunner::class)
class LiveSubsTest {
    private fun text(mime: String, lang: String?) = TrackGroup(Format.Builder().setSampleMimeType(mime).setLanguage(lang).build())

    @Test fun menuAndChoice() {
        val video = TrackGroup(Format.Builder().setSampleMimeType(MimeTypes.VIDEO_H264).build())
        val tracks = Tracks(listOf(
            Tracks.Group(video, false, intArrayOf(C.FORMAT_HANDLED), booleanArrayOf(true)),
            Tracks.Group(text(MimeTypes.APPLICATION_DVBSUBS, "ro"), false, intArrayOf(C.FORMAT_HANDLED), booleanArrayOf(true)),
            Tracks.Group(text(MimeTypes.APPLICATION_CEA608, null), false, intArrayOf(C.FORMAT_HANDLED), booleanArrayOf(false))))
        val subs = liveSubsOf(tracks)
        check(subs.map { it.label } == listOf("Romanian · DVB", "Subtitles · captions")) { subs.map { it.label } }
        check(subs.map { it.lang } == listOf("ro", "und") && subs[0].selected && !subs[1].selected)

        val base = TrackSelectionParameters.Builder(org.robolectric.RuntimeEnvironment.getApplication()).build()
        val on = liveSubsParams(base, "ro")
        check(C.TRACK_TYPE_TEXT !in on.disabledTrackTypes && on.preferredTextLanguages == listOf("ro"))
        val off = liveSubsParams(on, "")
        check(C.TRACK_TYPE_TEXT in off.disabledTrackTypes && off.preferredTextLanguages.isEmpty())
    }
}
