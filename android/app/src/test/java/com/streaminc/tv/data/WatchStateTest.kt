package com.streaminc.tv.data

import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class WatchStateTest {
    private lateinit var prefs: Prefs
    private val e1 = PlayTarget("episode", 701, "Show · S01E01", parentTvdbId = 9201)
    private val e2 = PlayTarget("episode", 702, "Show · S01E02", parentTvdbId = 9201)
    private val movie = PlayTarget("movie", 301, "Northern Lights")
    private val hour = 3_600_000L

    @Before fun setUp() {
        prefs = Prefs(ApplicationProvider.getApplicationContext<android.content.Context>())
        prefs.setWatched(prefs.watchedKeys(), false)
        prefs.progressList().forEach { prefs.dropProgress(it.target) }
    }

    @Test fun finishingMarksWatchedAndLeavesContinueWatching() {
        prefs.saveProgress(movie, 30 * 60_000, 2 * hour)
        assertEquals(30 * 60_000L, prefs.progressFor(movie)?.positionMs)
        assertFalse(prefs.isWatched("movie:301"))
        prefs.saveProgress(movie, (2 * hour * 0.95).toLong(), 2 * hour)
        assertTrue(prefs.isWatched("movie:301"))
        assertNull(prefs.progressFor(movie))
    }

    @Test fun upNextStaysUntilYouReallyWatch() {
        prefs.saveProgress(e1, hour, hour)
        prefs.saveUpNext(e2)
        val entry = prefs.progressList().first()
        assertTrue(entry.upNext && entry.target.id == 702)
        assertNull(prefs.progressFor(e2)) // "Up next" is not real progress (no Resume)
        // Opened for 20 seconds and left: still "Up next".
        prefs.saveProgress(e2, 20_000, hour)
        assertTrue(prefs.progressList().first { it.target.id == 702 }.upNext)
        // Watched 10 minutes: becomes normal progress, replacing the suggestion.
        prefs.saveProgress(e2, 10 * 60_000, hour)
        val list = prefs.progressList().filter { it.target.id == 702 }
        assertEquals(1, list.size)
        assertFalse(list[0].upNext)
    }

    @Test fun oneUpNextPerSeriesAndNotForWatchedEpisodes() {
        prefs.saveUpNext(e1)
        prefs.saveUpNext(e2)
        assertEquals(listOf(702), prefs.progressList().filter { it.upNext }.map { it.target.id })
        prefs.setWatched("episode:703", true)
        prefs.saveUpNext(PlayTarget("episode", 703, "S01E03", parentTvdbId = 9201))
        assertEquals(listOf(702), prefs.progressList().filter { it.upNext }.map { it.target.id })
    }

    @Test fun seriesRememberTracks() {
        assertNull(prefs.seriesSubs(9201))
        prefs.setSeriesSubs(9201, "online:ro")
        prefs.setSeriesAudio(9201, "en")
        assertEquals("online:ro", prefs.seriesSubs(9201))
        assertEquals("en", prefs.seriesAudio(9201))
        assertNull(prefs.seriesSubs(1234))
    }
}
