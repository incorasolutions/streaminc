package com.streaminc.tv

import android.graphics.Bitmap
import android.os.Looper
import androidx.compose.runtime.Composable
import android.graphics.Canvas
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.test.pressKey
import androidx.compose.ui.test.performKeyInput
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.test.performTextInput
import androidx.compose.foundation.layout.fillMaxSize
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.navigation.compose.rememberNavController
import androidx.test.core.app.ApplicationProvider
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.Prefs
import com.streaminc.tv.ui.AppBackground
import com.streaminc.tv.ui.AppState
import com.streaminc.tv.ui.HomeScreen
import com.streaminc.tv.ui.SearchScreen
import com.streaminc.tv.ui.AppFrame
import com.streaminc.tv.ui.PersonScreen
import com.streaminc.tv.ui.PlayerMenu
import com.streaminc.tv.ui.MovieScreen
import com.streaminc.tv.ui.SeriesScreen
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.layout.padding
import androidx.navigation.compose.composable
import com.streaminc.tv.ui.SettingsScreen
import androidx.compose.ui.test.requestFocus
import androidx.compose.ui.test.assert
import com.streaminc.tv.ui.SourcesScreen
import com.streaminc.tv.ui.StreamincTheme
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okio.Buffer
import org.junit.After
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/**
 * Renders real screens against a fake bridge and saves PNGs to app/build/screenshots/.
 * Run: ./gradlew testDebugUnitTest --tests '*ScreenshotTest*'
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w960dp-h540dp-land-xhdpi")
class ScreenshotTest {
    @get:Rule val rule = createAndroidComposeRule<ComponentActivity>()
    private lateinit var server: MockWebServer
    private lateinit var prefs: Prefs
    private lateinit var bridge: FakeBridge

    @Before fun setUp() {
        server = MockWebServer()
        bridge = FakeBridge(this::url)
        server.dispatcher = bridge
        server.start()
        // Behave like a real Android TV (Compose uses TV-specific scrolling there).
        shadowOf(ApplicationProvider.getApplicationContext<android.app.Application>().packageManager)
            .setSystemFeature(android.content.pm.PackageManager.FEATURE_LEANBACK, true)
        prefs = Prefs(ApplicationProvider.getApplicationContext<android.content.Context>())
        prefs.bridgeUrl = server.url("/").toString()
    }

    @After fun tearDown() = server.shutdown()

    private fun url(path: String) = server.url(path).toString()

    private fun shoot(name: String, content: @Composable (AppState) -> Unit) {
        rule.mainClock.autoAdvance = false
        rule.setContent {
            StreamincTheme {
                AppBackground {
                    val app = AppState(Api(prefs), prefs, rememberNavController())
                    content(app)
                }
            }
        }
        // Let network + image loading finish (real threads) while stepping the frame clock.
        repeat(70) {
            rule.mainClock.advanceTimeByFrame()
            shadowOf(Looper.getMainLooper()).idle()
            Thread.sleep(40)
        }
        val view = rule.activity.window.decorView
        val bmp = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
        view.draw(Canvas(bmp))
        val out = File("build/screenshots").apply { mkdirs() }
        File(out, "$name.png").outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    @Test fun home() = shoot("1-home") { HomeScreen(it) }

    /** Very tall "TV" so the rows below the banner are visible in one picture. */
    @Config(qualifiers = "w960dp-h1500dp-land-xhdpi")
    @Test fun homeRows() = shoot("1b-home-rows") { HomeScreen(it) }
    @Test fun movie() = shoot("2-movie") { MovieScreen(it, 301) }
    @Test fun series() = shoot("3-series") { SeriesScreen(it, 9201) }

    /** Episodes 1-2 watched (✓), the season button, and "Play S01E03" picks up after the last watched one. */
    @Test fun seriesWatched() {
        prefs.setWatched(listOf("episode:701", "episode:702"), true)
        shoot("3b-series-watched") { SeriesScreen(it, 9201) }
        rule.onNodeWithText("Play S01E03", substring = true).assertExists()
        rule.onNodeWithText("Mark season watched", substring = true).assertExists()
        prefs.setWatched(prefs.watchedKeys(), false)
    }

    /** Home: after finishing an episode, the next one is first in Continue watching as "Up next". */
    @Test fun homeUpNext() {
        prefs.saveUpNext(com.streaminc.tv.data.PlayTarget("episode", 703, "The Glass Harbor · S01E03 · Chapter 3",
            url("/art/still3.png"), 9201))
        shoot("1b-home-up-next") { HomeScreen(it) }
        rule.onAllNodesWithText("Up next", substring = true).fetchSemanticsNodes().let { check(it.isNotEmpty()) }
        prefs.progressList().forEach { prefs.dropProgress(it.target) }
    }

    @Test fun skipIntro() = shoot("12-skip-intro") {
        androidx.compose.foundation.layout.Box(androidx.compose.ui.Modifier.fillMaxSize()) {
            coil.compose.AsyncImage(url("/art/fanart3.png"), null, contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                modifier = androidx.compose.ui.Modifier.fillMaxSize())
            com.streaminc.tv.ui.SkipIntroButton(androidx.compose.ui.Modifier.align(androidx.compose.ui.Alignment.BottomEnd), lifted = false) {}
        }
    }

    @androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
    @Test fun markersPanel() = shoot("13-intro-markers") {
        val ctx = androidx.compose.ui.platform.LocalContext.current
        val player = androidx.compose.runtime.remember { androidx.media3.exoplayer.ExoPlayer.Builder(ctx).build() }
        androidx.compose.foundation.layout.Box(androidx.compose.ui.Modifier.fillMaxSize()) {
            coil.compose.AsyncImage(url("/art/fanart3.png"), null, contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                modifier = androidx.compose.ui.Modifier.fillMaxSize())
            com.streaminc.tv.ui.MarkersPanel(
                player, com.streaminc.tv.data.Segments(
                    intro = com.streaminc.tv.data.IntroRange(62_000, 131_000, "series"),
                    markers = com.streaminc.tv.data.Markers(62_000, 131_000, 45_000), creditsBeforeEndMs = 45_000,
                    creditsSource = "series"),
                androidx.compose.ui.Modifier.align(androidx.compose.ui.Alignment.CenterEnd), onSave = {}, onClose = {},
            )
        }
    }

    /** Home after a request from a phone: notice at the top + "Requested from your phone" row. */
    @Test fun homeRequests() {
        bridge.withRequests = true
        prefs.lastRequestSeen = 0
        shoot("14-home-requests") { HomeScreen(it) }
        rule.onNodeWithText("Requested from your phone").assertExists()
        rule.onNodeWithText("New request from Ana", substring = true).assertExists()
    }

    /** A finished request shows "✓ Available" for a day, then leaves the "Requested from your phone" row. */
    @Test fun finishedRequestsLeaveTheRow() {
        fun r(state: String, status: String = "") = com.streaminc.tv.data.RequestItem("movie", tmdbId = 1, state = state, status = status)
        val all = listOf(r("downloading"), r("wanted"), r("ready"), r("wanted", "Not in Radarr any more"))
        val now = 1_000_000L
        val justNow = com.streaminc.tv.ui.pendingRequests(all, { now - 3600 }, now)        // finished an hour ago
        check(justNow.map { it.state } == listOf("downloading", "wanted", "ready")) { "$justNow" }
        check(justNow.last().toItem().badge == "✓ Available")
        val dayLater = com.streaminc.tv.ui.pendingRequests(all, { now - 90_000 }, now)     // finished yesterday
        check(dayLater.map { it.state } == listOf("downloading", "wanted")) { "$dayLater" }
    }

    /** Up next replaces the player with the next episode's player: the app must survive it (it used to close). */
    @Test fun playerToNextPlayerDoesNotCrash() {
        rule.mainClock.autoAdvance = false
        var app: AppState? = null
        rule.setContent {
            StreamincTheme {
                val nav = androidx.navigation.compose.rememberNavController()
                val a = androidx.compose.runtime.remember { AppState(Api(prefs), prefs, nav) }
                app = a
                androidx.navigation.compose.NavHost(nav, startDestination = "home") {
                    composable("home") { androidx.tv.material3.Text("home") }
                    composable("player/{t}") { com.streaminc.tv.ui.PlayerScreen(a, AppState.dec(it.arguments?.getString("t"))) }
                }
            }
        }
        fun frames(n: Int) = repeat(n) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(10) }
        frames(5)
        rule.runOnUiThread { app!!.play(com.streaminc.tv.data.PlayTarget("episode", 701, "S01E01", parentTvdbId = 9201)) }
        frames(40)
        rule.runOnUiThread { app!!.play(com.streaminc.tv.data.PlayTarget("episode", 702, "S01E02", parentTvdbId = 9201), replaceCurrent = true) }
        frames(60)
        // Still one player on top of home: Back returns home, the app does not close.
        rule.runOnUiThread { check(app!!.nav.previousBackStackEntry?.destination?.route == "home") { "back stack lost: ${app!!.nav.currentBackStackEntry?.destination?.route}" } }
    }

    /** Playing a movie again uses the subtitle chosen last time (the bridge's copy), with its sync; no new search. */
    @Test fun playerReusesSavedSubtitle() {
        bridge.savedSubtitle = """{"id":"s3","lang":"ro","langName":"Română","provider":"Subs.ro","label":"Northern Lights","offset":1500}"""
        bridge.subtitleCalls.clear()
        try {
            rule.mainClock.autoAdvance = false
            var app: AppState? = null
            rule.setContent {
                StreamincTheme {
                    val nav = androidx.navigation.compose.rememberNavController()
                    val a = androidx.compose.runtime.remember { AppState(Api(prefs), prefs, nav) }
                    app = a
                    androidx.navigation.compose.NavHost(nav, startDestination = "home") {
                        composable("home") { androidx.tv.material3.Text("home") }
                        composable("player/{t}") { com.streaminc.tv.ui.PlayerScreen(a, AppState.dec(it.arguments?.getString("t"))) }
                    }
                }
            }
            fun frames(n: Int) = repeat(n) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(10) }
            frames(5)
            rule.runOnUiThread { app!!.play(com.streaminc.tv.data.PlayTarget("movie", 301, "Northern Lights")) }
            var done = false
            repeat(150) { if (!done) { frames(1); done = bridge.subtitleCalls.any { it == "GET /api/subtitles/file/s3" } } }
            check(done) { "calls: ${bridge.subtitleCalls}" }
            check(bridge.subtitleCalls.none { it.startsWith("SEARCH") }) { "searched again: ${bridge.subtitleCalls}" }
        } finally { bridge.savedSubtitle = null }
    }

    /** Finished S01E02 and the app closed before saving "Up next": home still offers S01E03 in Continue watching. */
    @Test fun homeOffersNextAfterFinishedEpisode() {
        // Start clean: other tests may have left progress or "watched" marks for this series.
        prefs.progressList().forEach { prefs.dropProgress(it.target) }
        prefs.setWatched(prefs.watchedKeys(), false)
        val e2 = com.streaminc.tv.data.PlayTarget("episode", 702, "The Glass Harbor · S01E02 · Chapter 2", parentTvdbId = 9201)
        prefs.saveProgress(e2, 3_000_000, 3_000_000)
        prefs.progressList().forEach { prefs.dropProgress(it.target) }
        shoot("1c-home-next-after-finish") { HomeScreen(it) }
        val entry = prefs.progressList().first()
        check(entry.upNext && entry.target.id == 703) { "expected Up next S01E03, got $entry" }
        // Up next is filled in the background after home appears: give it a moment to slot in.
        var shown = false
        val until = System.currentTimeMillis() + 20_000   // up to 20 s: the test machine can be slow when the whole suite runs
        while (!shown && System.currentTimeMillis() < until) {
            run {
                rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(20)
                shown = rule.onAllNodesWithText("S01E03", substring = true).fetchSemanticsNodes().isNotEmpty()
            }
        }
        check(shown) {
            "Up next card not shown; progress=${prefs.progressList().map { it.target.id to it.upNext }}; texts=" +
                rule.onAllNodes(androidx.compose.ui.test.hasText("", substring = true)).fetchSemanticsNodes().take(25)
                    .mapNotNull { n -> n.config.firstOrNull { e -> e.key.name == "Text" }?.value?.toString() }
        }
        prefs.progressList().forEach { prefs.dropProgress(it.target) }
        prefs.setWatched(prefs.watchedKeys(), false)
    }

    /** A slow bridge answer for the extras (Up next, phone requests) must not keep home on "Loading…". */
    @Test fun homeNotBlockedBySlowExtras() {
        bridge.slowExtras = true
        prefs.saveProgress(com.streaminc.tv.data.PlayTarget("episode", 702, "S01E02", parentTvdbId = 9201), 3_000_000, 3_000_000)
        try {
            shoot("1d-home-slow-bridge") { HomeScreen(it) }   // ~3 s of frames
            rule.onNodeWithText("Top 10 today").assertExists()
        } finally {
            bridge.slowExtras = false
            prefs.progressList().forEach { prefs.dropProgress(it.target) }
            prefs.setWatched(prefs.watchedKeys(), false)
        }
    }

    /** Holding ◀/▶ for ~2 hours of film: a held press (20 repeats/s, every 2nd counts) crosses it in about 10 s. */
    @Test fun holdingCrossesAMovieQuickly() {
        var pos = 0L; var repeat = 1
        while (pos < 2 * 3_600_000L) { if (repeat % 2 == 0) pos += com.streaminc.tv.ui.holdStep(repeat); repeat++ }
        check(repeat / 20.0 < 12) { "took ${repeat / 20.0} s of holding" }
        check(com.streaminc.tv.ui.holdStep(1) == 30_000L) { "first steps must stay small" }
    }

    @androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
    @Test fun seekPreview() = shoot("15-seek-preview") {
        val ctx = androidx.compose.ui.platform.LocalContext.current
        val player = androidx.compose.runtime.remember {
            object : androidx.media3.common.ForwardingPlayer(androidx.media3.exoplayer.ExoPlayer.Builder(ctx).build()) {
                override fun getDuration() = 7_082_000L
                override fun getCurrentPosition() = 2_400_000L
            }
        }
        androidx.compose.foundation.layout.Box(androidx.compose.ui.Modifier.fillMaxSize()) {
            coil.compose.AsyncImage(url("/art/fanart2.png"), null, contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                modifier = androidx.compose.ui.Modifier.fillMaxSize())
            com.streaminc.tv.ui.SeekPreview(player, 5_025_000L, 0L, visible = true,
                modifier = androidx.compose.ui.Modifier.align(androidx.compose.ui.Alignment.BottomCenter))
        }
    }

    /** Moving to another library folder: the note follows the move to the end (it used to stay on "Moving…"). */
    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    @Test fun moveShowsWhenDone() {
        var checks = 0
        val roots = listOf(com.streaminc.tv.data.RootFolder("/movies", "Movies"),
            com.streaminc.tv.data.RootFolder("/kids_movies", "Kids movies", kids = true))
        rule.mainClock.autoAdvance = false
        rule.setContent {
            StreamincTheme { AppBackground {
                androidx.compose.foundation.layout.Column(androidx.compose.ui.Modifier.padding(64.dp)) {
                    com.streaminc.tv.ui.LibraryPicker(roots, "/movies", inLibrary = true, onSelect = {},
                        check = { checks++; com.streaminc.tv.data.MoveStatus(done = checks >= 2) }) { }
                }
            } }
        }
        fun frames(ms: Long) { rule.mainClock.advanceTimeBy(ms); shadowOf(Looper.getMainLooper()).idle() }
        frames(200)
        val button = rule.onNode(androidx.compose.ui.test.hasText("Move to Kids movies") and androidx.compose.ui.test.hasClickAction())
        button.requestFocus(); frames(100)
        rule.onRoot().performKeyInput { pressKey(Key.DirectionCenter) }; frames(200)   // "Press again to move"
        rule.onRoot().performKeyInput { pressKey(Key.DirectionCenter) }; frames(500)
        rule.onNodeWithText("Moving to Kids movies", substring = true).assertExists()
        frames(3_500); frames(3_500)
        rule.onNodeWithText("✓ Moved to Kids movies").assertExists()
    }

    /** Optional add-ons stay hidden until the bridge has them set up. */
    @Test fun liveTvHiddenUnlessSetUp() {
        val app = AppState(Api(prefs), prefs, androidx.navigation.NavHostController(ApplicationProvider.getApplicationContext()))
        kotlinx.coroutines.runBlocking { app.loadFeatures() }
        check(!app.liveTvEnabled)
        bridge.liveTv = true
        kotlinx.coroutines.runBlocking { app.loadFeatures() }
        check(app.liveTvEnabled)
        bridge.liveTv = false
    }

    @Test fun musicHome() = shoot("18-music") { com.streaminc.tv.ui.MusicScreen(it) }

    @Test fun musicAlbum() = shoot("19-music-album") { com.streaminc.tv.ui.MusicTracksScreen(it, "al1", playlist = false) }

    @Test fun musicNowPlaying() = shoot("20-now-playing") { app ->
        androidx.compose.runtime.LaunchedEffect(Unit) {
            val album = app.api.musicAlbum("al1")
            app.music.play(album.songs, 2)
            app.music.pause()
        }
        com.streaminc.tv.ui.NowPlayingScreen(app)
    }

    /** Catalog artist page: Follow + albums; OK on an album asks aurral for it (once), with a confirmation. */
    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    @Test fun musicGetAlbum() {
        shoot("21-music-catalog-artist") { com.streaminc.tv.ui.CatalogArtistScreen(it, "art-1") }
        rule.onNodeWithText("Follow (new releases)", substring = true).assertExists()
        rule.onNodeWithText("✓ In your library").assertExists()   // album 2 is complete
        rule.onNode(androidx.compose.ui.test.hasText("Album 1") and androidx.compose.ui.test.hasClickAction(), useUnmergedTree = false)
        val tile = rule.onAllNodes(androidx.compose.ui.test.hasClickAction())
            .fetchSemanticsNodes().size
        check(tile > 2)
        rule.onAllNodes(androidx.compose.ui.test.hasClickAction())[1].requestFocus()   // first album tile
        repeat(5) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
        rule.onRoot().performKeyInput { pressKey(Key.DirectionCenter) }
        repeat(60) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(15) }
        check(bridge.musicRequestsSent.size == 1 && "\"alb-1\"" in bridge.musicRequestsSent[0]) { "sent: ${bridge.musicRequestsSent}" }
        rule.onNodeWithText("aurral is fetching", substring = true).assertExists()
    }

    /** aurral's Discover rows on the Music page (with the aurral API key). */
    @Test fun musicDiscover() {
        shoot("22-music-discover") { app -> app.musicRequestsEnabled = true; com.streaminc.tv.ui.MusicScreen(app) }
        rule.onNodeWithText("Made for you").assertExists()
        rule.onNodeWithText("New to You").assertExists()
    }

    /** An aurral playlist: owned songs play in full, the rest as previews; Get playlist asks aurral for the missing ones. */
    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    @Test fun musicDiscoverPlaylist() {
        shoot("23-music-discover-playlist") { com.streaminc.tv.ui.DiscoverPlaylistScreen(it, "discovery:new-to-you") }
        rule.onNodeWithText("2 of 5 songs in your library", substring = true).assertExists()
        rule.onNodeWithText("Ella Mai · preview").assertExists()
        rule.onNodeWithText("↓  Get playlist").assertIsDisplayed()
        rule.onRoot().performKeyInput { pressKey(Key.DirectionRight) }; repeat(10) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
        rule.onRoot().performKeyInput { pressKey(Key.DirectionRight) }; repeat(10) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
        rule.onRoot().performKeyInput { pressKey(Key.DirectionCenter) }
        repeat(60) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(15) }
        check(bridge.musicRequestsSent.any { it.endsWith("discovery%3Anew-to-you/get") || it.endsWith("discovery:new-to-you/get") }) { "sent: ${bridge.musicRequestsSent}" }
        rule.onNodeWithText("aurral downloads the 3 missing songs", substring = true).assertExists()
    }

    /** Live TV and Music sit next to Search and the menu, once they are set up. */
    @Test fun topBarAddons() {
        bridge.liveTv = true; bridge.music = true
        try {
            val app = AppState(Api(prefs), prefs, androidx.navigation.NavHostController(ApplicationProvider.getApplicationContext()))
            kotlinx.coroutines.runBlocking { app.loadFeatures() }   // features known before the screen is drawn
            rule.setContent { StreamincTheme { AppFrame(app, "home") {} } }
            rule.onNode(androidx.compose.ui.test.hasContentDescription("Live TV"), useUnmergedTree = true).assertExists()
            rule.onNode(androidx.compose.ui.test.hasContentDescription("Music"), useUnmergedTree = true).assertExists()
        } finally { bridge.liveTv = false; bridge.music = false }
    }

    @Test fun releaseLabels() {
        check(com.streaminc.tv.ui.releaseLabel("2026-11-19", today = "2026-11-22").startsWith("Released"))
        check(com.streaminc.tv.ui.releaseLabel("2026-12-05", today = "2026-11-22").startsWith("Out"))
        val now = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", java.util.Locale.US)
            .apply { timeZone = java.util.TimeZone.getTimeZone("UTC") }.parse("2026-11-22T13:00:00")!!.time
        check(com.streaminc.tv.ui.newsAge("2026-11-22T10:00:00Z", now) == "3 hours ago")
    }

    @Test fun lyricsFollowTheSong() {
        val l = com.streaminc.tv.data.Lyrics(true, listOf(com.streaminc.tv.data.LyricLine(0, "a"),
            com.streaminc.tv.data.LyricLine(4000, "b"), com.streaminc.tv.data.LyricLine(8000, "c")))
        check(com.streaminc.tv.ui.currentLine(l, 0) == 0)
        check(com.streaminc.tv.ui.currentLine(l, 5000) == 1)
        check(com.streaminc.tv.ui.currentLine(l, 99_000) == 2)
        check(com.streaminc.tv.ui.currentLine(l.copy(synced = false), 5000) == -1)
    }

    @Test fun musicHiddenUnlessSetUp() {
        val app = AppState(Api(prefs), prefs, androidx.navigation.NavHostController(ApplicationProvider.getApplicationContext()))
        kotlinx.coroutines.runBlocking { app.loadFeatures() }
        check(!app.musicEnabled)
        bridge.music = true
        kotlinx.coroutines.runBlocking { app.loadFeatures() }
        check(app.musicEnabled)
        bridge.music = false
    }

    @Test fun liveNumbers() {
        val ch = listOf(com.streaminc.tv.data.LiveChannel("a", 1.0), com.streaminc.tv.data.LiveChannel("b", 2.0),
            com.streaminc.tv.data.LiveChannel("c", 12.0))
        check(com.streaminc.tv.ui.channelForNumber(ch, "12") == 2)
        check(com.streaminc.tv.ui.channelForNumber(ch, "5") == 2) { "closest higher channel" }
        check(com.streaminc.tv.ui.channelForNumber(ch, "99") == null)
        check(com.streaminc.tv.ui.digitOf(android.view.KeyEvent.KEYCODE_7) == 7)
        check(com.streaminc.tv.ui.digitOf(android.view.KeyEvent.KEYCODE_NUMPAD_3) == 3)
    }

    /** The remote: CH+ zaps, typed numbers tune, "last channel" goes back. */
    @Test fun liveRemote() {
        prefs.liveChannel = "c1"; prefs.livePrevious = ""
        shoot("16-live-tv") { com.streaminc.tv.ui.LiveTvScreen(it) }
        fun key(code: Int) {
            val h = com.streaminc.tv.KeyBus.handler!!
            rule.runOnUiThread {
                h(android.view.KeyEvent(android.view.KeyEvent.ACTION_DOWN, code))
                h(android.view.KeyEvent(android.view.KeyEvent.ACTION_UP, code))
            }
        }
        fun wait(ms: Long) = repeat((ms / 16).toInt()) {
            rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(5)
        }
        check(prefs.liveChannel == "c1")
        key(android.view.KeyEvent.KEYCODE_CHANNEL_UP); wait(1_000)
        check(prefs.liveChannel == "c2") { "CH+ -> ${prefs.liveChannel}" }
        key(android.view.KeyEvent.KEYCODE_1); key(android.view.KeyEvent.KEYCODE_2); wait(2_500)
        check(prefs.liveChannel == "c12") { "typed 12 -> ${prefs.liveChannel}" }
        key(android.view.KeyEvent.KEYCODE_LAST_CHANNEL); wait(800)
        check(prefs.liveChannel == "c2") { "last channel -> ${prefs.liveChannel}" }
    }

    /** Regression: the now/next refresh used to switch back to the channel Live TV was opened with. */
    @Test fun liveStaysOnChannelAfterRefresh() {
        com.streaminc.tv.ui.liveRefreshMs = 1_500
        prefs.liveChannel = "c1"; prefs.livePrevious = ""
        try {
            shoot("16c-live-refresh") { com.streaminc.tv.ui.LiveTvScreen(it) }
            fun key(code: Int) = com.streaminc.tv.KeyBus.handler!!.let { h -> rule.runOnUiThread {
                h(android.view.KeyEvent(android.view.KeyEvent.ACTION_DOWN, code)); h(android.view.KeyEvent(android.view.KeyEvent.ACTION_UP, code)) } }
            fun wait(ms: Long) = repeat((ms / 16).toInt()) {
                rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(5)
            }
            key(android.view.KeyEvent.KEYCODE_CHANNEL_UP); wait(1_000)
            check(prefs.liveChannel == "c2")
            wait(4_000)   // two refreshes
            check(prefs.liveChannel == "c2") { "after refresh: ${prefs.liveChannel}" }
            // Every channel starts as "stretch to 16:9"; Menu = picture size, remembered for this channel only.
            check(prefs.liveZoom("c2") == 2 && prefs.liveZoom("c1") == 2)
            key(android.view.KeyEvent.KEYCODE_MENU); wait(300)
            check(prefs.liveZoom("c2") == 0) { "zoom ${prefs.liveZoom("c2")}" }
            check(prefs.liveZoom("c1") == 2)
        } finally {
            com.streaminc.tv.ui.liveRefreshMs = 60_000
        }
    }

    @Test fun liveChannelList() = shoot("17-live-channels") {
        val ch = runCatching { kotlinx.coroutines.runBlocking { it.api.liveChannels().channels } }.getOrDefault(emptyList())
        androidx.compose.foundation.layout.Box(androidx.compose.ui.Modifier.fillMaxSize()) {
            coil.compose.AsyncImage(url("/art/fanart1.png"), null, contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                modifier = androidx.compose.ui.Modifier.fillMaxSize())
            if (ch.isNotEmpty()) com.streaminc.tv.ui.ChannelGuide(it, ch, "c1", onTune = {}, onClose = {})
        }
    }

    @Test fun upNextCard() = shoot("11-up-next") {
        androidx.compose.foundation.layout.Box(androidx.compose.ui.Modifier.fillMaxSize()) {
            coil.compose.AsyncImage(url("/art/fanart2.png"), null, contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                modifier = androidx.compose.ui.Modifier.fillMaxSize())
            com.streaminc.tv.ui.UpNext(
                com.streaminc.tv.data.NextEpisode(704, 1, 4, "Chapter 4", hasFile = true, still = url("/art/still4.png"),
                    seriesTitle = "The Glass Harbor", tvdbId = 9201),
                autoplay = true, modifier = androidx.compose.ui.Modifier.align(androidx.compose.ui.Alignment.BottomEnd),
                onPlay = {}, onCancel = {},
            )
        }
    }
    @Config(qualifiers = "w960dp-h2600dp-port-mdpi")
    @Test fun movieFull() = shoot("2b-movie-full") { MovieScreen(it, 301) }
    /** Pressing ▼ repeatedly must reach the very bottom of a movie page (the non-focusable Details panel). */
    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    @Test fun downReachesBottom() {
        bridge.rowDelayMs = 700
        shoot("9-movie-after-down") { MovieScreen(it, 301) }
        repeat(14) {
            rule.onRoot().performKeyInput { pressKey(Key.DirectionDown) }
            repeat(25) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(15) }
        }
        val view = rule.activity.window.decorView
        val bmp = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
        view.draw(Canvas(bmp))
        File("build/screenshots/9-movie-after-down.png").outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
        rule.onNodeWithText("Release group").assertIsDisplayed()
    }

    /** ▲ from the bottom must step back one row at a time (it used to jump straight to the buttons at the top). */
    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    @Test fun upWalksBackRowByRow() {
        bridge.rowDelayMs = 700
        shoot("9b-movie-up") { MovieScreen(it, 301) }
        fun press(k: Key, n: Int) = repeat(n) {
            rule.onRoot().performKeyInput { pressKey(k) }
            repeat(25) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(15) }
        }
        press(Key.DirectionDown, 14)
        rule.onNodeWithText("Release group").assertIsDisplayed()
        press(Key.DirectionUp, 1)
        rule.onNodeWithText("Reviews").assertIsDisplayed()
        press(Key.DirectionUp, 2)
        rule.onNodeWithText("More with", substring = true).assertIsDisplayed()
        check(rule.onAllNodesWithText("Move to", substring = true).fetchSemanticsNodes().isEmpty()) { "jumped to the top" }
    }

    /** First-run setup: ▼ from the address field goes to the API key, the invite code, then to "Save & test". */
    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    @Test fun setupDownReachesButton() {
        shoot("10-setup") { SettingsScreen(it, firstRun = true) {} }
        rule.onAllNodes(androidx.compose.ui.test.hasSetTextAction())[0].requestFocus()
        repeat(3) {
            rule.onRoot().performKeyInput { pressKey(Key.DirectionDown) }
            repeat(10) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
        }
        rule.onNode(androidx.compose.ui.test.isFocused()).assert(androidx.compose.ui.test.hasText("Save & test"))
    }

    /** Invited? Address + invite code: the TV gets its own key from the bridge. */
    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    @Test fun joinWithInviteCode() {
        val url = prefs.bridgeUrl
        shoot("25-join-invite") { SettingsScreen(it, firstRun = true) {} }
        val fields = rule.onAllNodes(androidx.compose.ui.test.hasSetTextAction())
        fields[0].performTextReplacement(url)
        fields[2].performTextInput("k7q2-9mxa")
        rule.onNode(androidx.compose.ui.test.hasText("Save & test") and androidx.compose.ui.test.hasClickAction()).requestFocus()
        repeat(5) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
        rule.onRoot().performKeyInput { pressKey(Key.DirectionCenter) }
        repeat(80) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(15) }
        check(bridge.joins.size == 1 && "K7Q2-9MXA" in bridge.joins[0]) { "joins: ${bridge.joins}" }
        check(prefs.apiKey == "ana-own-key") { "key: ${prefs.apiKey}" }
        prefs.apiKey = ""
    }

    /** A watch-only (invited) account doesn't get download buttons. */
    @Test fun watchOnlyHidesDownloads() {
        bridge.watchOnly = true
        try {
            shoot("26-watch-only") { app ->
                androidx.compose.runtime.LaunchedEffect(Unit) { app.loadFeatures() }
                MovieScreen(app, 301)
            }
            repeat(40) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(25) }
            check(rule.onAllNodesWithText("☰  Choose stream").fetchSemanticsNodes().isEmpty()) { "Choose stream still shown" }
        } finally { bridge.watchOnly = false }
    }

    /** A load cancelled under a screen that stays open (the "Something went wrong · The coroutine scope left the
     *  composition" seen on the TV) must load again, never end as an error or stay on "Loading…". */
    @Test fun cancelledLoadIsNotAnError() {
        rule.mainClock.autoAdvance = false
        var attempts = 0
        var seen: com.streaminc.tv.ui.Load<String>? = null
        rule.setContent {
            val loaded = com.streaminc.tv.ui.rememberLoad {
                attempts++
                if (attempts == 1) throw kotlinx.coroutines.CancellationException("The coroutine scope left the composition")
                "home"
            }
            seen = loaded.state
        }
        repeat(20) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
        check(seen is com.streaminc.tv.ui.Load.Ok && attempts == 2) { "state: $seen after $attempts attempts" }
    }

    /** What to watch: filters go to the bridge, and picking one reloads from page 1. */
    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    @Test fun explore() {
        bridge.exploreQueries.clear()
        shoot("27-what-to-watch") { app -> AppFrame(app, "explore") { com.streaminc.tv.ui.ExploreScreen(app) } }
        check(bridge.exploreQueries.any { "kind=movie" in it && "sort=popular" in it && "page=1" in it }) { "${bridge.exploreQueries}" }
        rule.onNodeWithText("Any genre  ▾").requestFocus()
        repeat(5) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
        rule.onRoot().performKeyInput { pressKey(Key.DirectionCenter) }
        repeat(20) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
        rule.onNode(androidx.compose.ui.test.hasText("    Comedy") and androidx.compose.ui.test.hasClickAction()).requestFocus()
        repeat(5) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
        rule.onRoot().performKeyInput { pressKey(Key.DirectionCenter) }
        repeat(60) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(15) }
        check(bridge.exploreQueries.any { "genre=35" in it && "page=1" in it }) { "${bridge.exploreQueries}" }
        rule.onNodeWithText("Comedy  ▾").assertExists()
    }

    @Test fun person() = shoot("5-person") { PersonScreen(it, 6384) }
    @Test fun subtitleMenu() = shoot("6-subtitles-menu") { app -> menu(app, "subs") }
    @Test fun styleMenu() = shoot("7-style-menu") { app -> menu(app, "style") }

    @androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
    @Composable
    private fun menu(app: AppState, tab: String) {
        val ctx = androidx.compose.ui.platform.LocalContext.current
        val player = androidx.compose.runtime.remember { androidx.media3.exoplayer.ExoPlayer.Builder(ctx).build() }
        androidx.compose.foundation.layout.Box(androidx.compose.ui.Modifier.fillMaxSize()) {
            coil.compose.AsyncImage(url("/art/fanart2.png"), null, contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                modifier = androidx.compose.ui.Modifier.fillMaxSize())
            androidx.compose.foundation.layout.Box(androidx.compose.ui.Modifier.align(androidx.compose.ui.Alignment.CenterEnd)) {
                PlayerMenu(app, PlayTarget("movie", 301, "Northern Lights"), player, tab, 0, null, 0,
                    {}, {}, {}, { _, _ -> }, {}, {}, {}, {})
            }
        }
    }

    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    /** Profiles on the TV: Who's watching? with the Kids profile; from a Kids profile, a grown-up one asks for the PIN. */
    @Test fun whoIsWatchingTv() {
        prefs.profileKids = true; prefs.profileId = "k1"
        try {
            shoot("27-who-is-watching") { app ->
                app.profiles = com.streaminc.tv.data.ProfileList(listOf(
                    com.streaminc.tv.data.Profile("main", "Alex", 0), com.streaminc.tv.data.Profile("k1", "Ana", 3, kids = true)), pinSet = true)
                com.streaminc.tv.ui.WhoIsWatching(app)
            }
            rule.onNodeWithText("Who's watching?").assertExists()
            rule.onNodeWithText("Kids").assertExists()
            check(rule.onAllNodesWithText("Manage profiles").fetchSemanticsNodes().isEmpty()) { "Kids profile can't manage" }
            rule.onNode(androidx.compose.ui.test.hasText("Alex", substring = true) and androidx.compose.ui.test.hasClickAction()).requestFocus()
            repeat(5) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle() }
            rule.onRoot().performKeyInput { pressKey(Key.DirectionCenter) }
            repeat(40) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(10) }
            rule.onNodeWithText("PIN to switch to Alex").assertExists()
        } finally { prefs.profileKids = false; prefs.profileId = "" }
    }

    @Test fun search() = shoot("8-search") { AppFrame(it, "search") { SearchScreen(it) } }

    /** Already downloading: banner at the top; picking another release is refused, also when pressed again (never a second copy). */
    @OptIn(androidx.compose.ui.test.ExperimentalTestApi::class)
    @Test fun sourcesNoDuplicate() {
        bridge.downloading = true
        shoot("4b-streams-already-downloading") { SourcesScreen(it, PlayTarget("movie", 301, "Northern Lights (2025)")) }
        rule.onNodeWithText("Already downloading (40 %)", substring = true).assertExists()
        fun waitFor(n: Int) = repeat(n) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(30) }
        fun pressOk() {
            rule.onNode(androidx.compose.ui.test.hasText("Northern.Lights.2025.1080p.WEB-DL.DDP5.1.H.264", substring = true) and
                androidx.compose.ui.test.hasClickAction()).requestFocus()
            waitFor(5)
            rule.onRoot().performKeyInput { pressKey(Key.DirectionCenter) }
            waitFor(40)
        }
        pressOk()
        check(bridge.grabs.toList() == listOf("normal")) { "first press: ${bridge.grabs}" }
        rule.onNodeWithText("Already downloading (40%)", substring = true).assertExists()
        pressOk()
        check(bridge.grabs.toList() == listOf("normal", "normal")) { "second press: ${bridge.grabs}" }
    }

    @Test fun movieRatings() {
        shoot("2c-movie-ratings") { MovieScreen(it, 301) }
        rule.onNodeWithText("87%", substring = true).assertExists()
        rule.onNodeWithText("Metacritic", substring = true).assertExists()
        rule.onNodeWithText("★ 3.9", substring = true).assertExists()
    }

    @Test fun sources() = shoot("4-streams") { SourcesScreen(it, PlayTarget("movie", 301, "Northern Lights (2025)")) }
}

private class FakeBridge(val url: (String) -> String) : Dispatcher() {
    private fun art(kind: String, i: Int) = url("/art/$kind${i % 8}.png")

    private fun card(i: Int, title: String, type: String = "movie", hasFile: Boolean = false, year: Int = 2025) = """
        {"type":"$type","id":${if (type == "movie") i else 9000 + i},"tmdbId":$i,"title":"$title","year":$year,
         "overview":"A quiet engineer discovers a signal hidden in the northern sky and follows it across a frozen continent, with a team that slowly learns to trust each other.",
         "poster":"${art("poster", i)}","fanart":"${art("fanart", i)}","rating":${6.5 + (i % 3) * 0.6},
         "genres":["Adventure","Drama"],"inLibrary":$hasFile,"hasFile":$hasFile}
    """.trimIndent()

    private val titles = listOf("Northern Lights", "The Glass Harbor", "Midnight Orchard", "Paper Satellites",
        "Echoes of Avalon", "The Last Lighthouse", "Copper Sky", "Silent Meridian", "Blue Hour", "Iron Garden",
        "Saltwater Kings", "The Quiet Planet")

    private fun cards(offset: Int, type: String = "movie", n: Int = 12) =
        (0 until n).joinToString(",") { card(offset + it, titles[(offset + it) % titles.size], type, hasFile = it == 2) }

    @Volatile var rowDelayMs = 0L
    private fun now() = System.currentTimeMillis() / 1000
    @Volatile var withRequests = false
    @Volatile var downloading = false
    @Volatile var slowExtras = false
    @Volatile var liveTv = false
    @Volatile var music = false
    @Volatile var watchOnly = false
    val joins = java.util.Collections.synchronizedList(mutableListOf<String>())
    val exploreQueries = java.util.Collections.synchronizedList(mutableListOf<String>())
    @Volatile var savedSubtitle: String? = null
    val subtitleCalls = java.util.Collections.synchronizedList(mutableListOf<String>())
    val musicRequestsSent = java.util.Collections.synchronizedList(mutableListOf<String>())
    val grabs = java.util.Collections.synchronizedList(mutableListOf<String>())
    override fun dispatch(request: RecordedRequest): MockResponse {
        val path = request.requestUrl!!.encodedPath
        if (path.startsWith("/music/cover/")) {
            val n = (path.hashCode() and 7)
            val bytes = javaClass.classLoader!!.getResourceAsStream("art/poster$n.png").readBytes()
            return MockResponse().setHeader("Content-Type", "image/png").setBody(Buffer().write(bytes))
        }
        if (path.startsWith("/art/")) {
            val bytes = javaClass.classLoader!!.getResourceAsStream("art/" + path.removePrefix("/art/")).readBytes()
            return MockResponse().setHeader("Content-Type", "image/png").setBody(Buffer().write(bytes))
        }
        if (path.endsWith("/grab")) {
            val force = request.requestUrl!!.queryParameter("force") == "true"
            grabs += if (force) "force" else "normal"
            return if (downloading && !force) MockResponse().setResponseCode(409).setHeader("Content-Type", "application/json")
                .setBody("""{"detail":"Already downloading (40%): Northern.Lights.2025.1080p."}""")
            else MockResponse().setHeader("Content-Type", "application/json").setBody("""{"ok":true}""")
        }
        val json = when {
            path.endsWith("/existing") -> if (!downloading) """{"existing":null}"""
                else """{"existing":{"state":"downloading","release":"Northern.Lights.2025.1080p.WEB-DL","progress":0.4}}"""
            path == "/api/library" -> """{"movies":[${cards(300, n = 8).replace("\"hasFile\"", "\"rootFolder\":\"/movies\",\"hasFile\"")},
                ${cards(320, n = 6).replace("\"hasFile\"", "\"rootFolder\":\"/kids-movies\",\"hasFile\"")}],
                "series":[${cards(9200, "series", 8)}],
                "movieRoots":[{"path":"/movies","label":"Movies"},{"path":"/kids-movies","label":"Kids movies","kids":true}]}"""
            path == "/api/discover" -> """{"hero":[${card(301, "Northern Lights", hasFile = true)},${card(305, "Echoes of Avalon")}],
                "rows":[
                 {"title":"Top 10 today","subtitle":"What everyone is watching right now","style":"top10","items":[${cards(100, n = 10)}]},
                 {"title":"In cinemas now","subtitle":"Playing in theatres (RO)","style":"poster","items":[${cards(200)}]},
                 {"title":"Popular on Netflix","subtitle":"Hits on Netflix this week, ready to grab here","style":"wide","items":[${cards(400, "series")}]},
                 {"title":"Because you watched Northern Lights","subtitle":"More like something you enjoyed","style":"poster","items":[${cards(500)}]}
                ]}"""
            path == "/api/movie/301" -> card(301, "Northern Lights", hasFile = false).dropLast(1) +
                ""","certification":"PG-13","runtime":128,"rootFolder":"/kids-movies","imdbRating":7.9,
                "file":{"quality":"WEBDL-2160p","resolution":"3840x2160","videoCodec":"HEVC","hdr":"HDR10","audio":"EAC3 Atmos 5.1","size":18200000000,"releaseGroup":"FLUX","audioLanguages":"English / Romanian","subtitles":"English / Romanian"},
                "roots":[{"path":"/movies","label":"Movies"},{"path":"/kids-movies","label":"Kids movies","kids":true}],"status":{"state":"downloading","progress":0.37,"buffered":0.6,
                "playable":true,"streamPath":"/stream/movie/301","downloadSpeed":7340032,"seeds":148}}"""
            path == "/api/movie/301/status" -> """{"state":"downloading","progress":0.37,"buffered":0.6,"playable":true,"downloadSpeed":7340032,"seeds":148}"""
            path.startsWith("/api/reviews/") -> """{"reviews":[
                {"id":"r1","author":"filmbuff42","rating":8,"date":"2025-12-02","content":"A patient, beautifully shot story. The second half drags a little, but the ending more than makes up for it. Ana Petrescu is outstanding."},
                {"id":"r2","author":"Mihai","rating":9,"date":"2025-12-10","content":"Cel mai frumos film SF al anului. Muzica și imaginea sunt superbe."},
                {"id":"r3","author":"northernfan","rating":6,"date":"2026-01-04","content":"Good, not great. Worth it for the visuals alone."}]}"""
            path.startsWith("/api/more/") -> """{"items":[${cards(800)}]}"""
            path.startsWith("/api/similar/") -> """{"items":[${cards(600)}]}"""
            path.startsWith("/api/meta/") -> """{"tmdbId":1,"imdbId":"tt7654321",
                "ratings":[{"source":"tomatoes","label":"Rotten Tomatoes","value":87,"display":"87%"},
                  {"source":"popcorn","label":"Audience","value":91,"display":"91%"},
                  {"source":"metacritic","label":"Metacritic","value":74,"display":"74"},
                  {"source":"letterboxd","label":"Letterboxd","value":3.9,"display":"3.9"}],"tagline":"Some signals are meant to be followed.",
                "runtime":128,"certification":"PG-13","genres":["Adventure","Drama","Sci-Fi"],"tmdbRating":7.8,
                "releaseDate":"2025-11-21","studios":["Northwind Pictures"],"collection":"Northern Lights Collection",
                "cast":[${(0 until 10).joinToString(",") { """{"id":${6384 + it},"name":"${listOf("Ana Petrescu","Mark Ellison","Jun Okada","Sofia Reyes","Tom Hardy-Lane","Ioana Marin","Leo Brandt","Maya Chen","Ravi Kapoor","Eva Stone")[it]}","role":"${listOf("Dr. Mira Holt","Captain Reyes","Ken","Lucia","Sergeant Cole","Nadia","Professor Vance","Ivy","Sam","Agent Ross")[it]}","photo":"${art("poster", it + 1)}"}""" }}],
                "crew":[{"id":9001,"name":"Clara Vogel","role":"Director","photo":"${art("poster", 6)}"}],
                "companies":[{"id":174,"name":"Northwind Pictures"}],
                "trailers":[{"key":"abc","name":"Official Trailer","type":"Trailer","thumb":"${art("fanart", 4)}"},
                            {"key":"def","name":"Teaser","type":"Teaser","thumb":"${art("fanart", 6)}"},
                            {"key":"ghi","name":"Behind the scenes","type":"Featurette","thumb":"${art("fanart", 1)}"}]}"""
            path.startsWith("/api/person/") -> """{"id":6384,"name":"Ana Petrescu","department":"Acting","birthday":"1988-04-12",
                "placeOfBirth":"Cluj-Napoca, Romania","photo":"${art("poster", 1)}","imdbId":"nm0001234",
                "biography":"Ana Petrescu is a Romanian actress known for her quiet intensity in science-fiction dramas. She trained at the National University of Theatre and Film in Bucharest before moving into international productions, and has since worked with directors across Europe and North America. Her breakthrough role as Dr. Mira Holt earned her several festival awards.",
                "knownFor":[${cards(700)}]}"""
            path.startsWith("/api/subtitles/saved/") -> {
                subtitleCalls += request.method + " " + path + " " + request.body.readUtf8()
                if (request.method == "PUT" || savedSubtitle == null) """{"saved":null}""" else """{"saved":$savedSubtitle}"""
            }
            path.startsWith("/api/subtitles/file/") -> {
                subtitleCalls += "GET $path"
                return MockResponse().setHeader("Content-Type", "application/x-subrip")
                    .setBody("1\n00:00:01,000 --> 00:00:04,000\nSalut din fișier\n")
            }
            path.startsWith("/api/subtitles/") -> { subtitleCalls += "SEARCH $path"; """{"subtitles":[
                {"id":"s1","provider":"OpenSubtitles v3","lang":"ro","langName":"Română","label":"Northern.Lights.2025.1080p.WEB-DL.srt","score":0.8},
                {"id":"s2","provider":"OpenSubtitles v3","lang":"ro","langName":"Română","label":"www_RegieLive_ro_Northern_Lights.srt","score":0.3},
                {"id":"s3","provider":"Subs.ro","lang":"ro","langName":"Română","label":"Northern Lights (2025) BluRay","score":0.2},
                {"id":"s4","provider":"OpenSubtitles v3","lang":"en","langName":"English","label":"Northern.Lights.2025.1080p.WEB-DL.ENG.srt","score":0.8},
                {"id":"s5","provider":"OpenSubtitles v3","lang":"en","langName":"English","label":"Northern Lights SDH.srt","score":0.1}]}""" }
            path.matches(Regex("/api/episode/70[0-9]/next")) -> {
                val id = path.split("/")[3].toInt() + 1
                """{"next":{"id":$id,"seasonNumber":1,"episodeNumber":${id - 700},"title":"Chapter ${id - 700}","aired":true,
                    "hasFile":true,"seriesTitle":"The Glass Harbor","tvdbId":9201,"still":"${art("still", id - 700)}"}}"""
            }
            path == "/api/health" -> if (watchOnly) """{"bridge":"0.20.0","features":{"liveTv":false,"music":false,"requests":false},
                "user":{"owner":false,"name":"Ana","kind":"kids","canRequest":false}}"""
                else """{"bridge":"0.17.0","features":{"liveTv":$liveTv,"music":$music}}"""
            path == "/api/explore/options" -> """{"sorts":[{"id":"popular","name":"Popular"},{"id":"trending","name":"Trending this week"},
                {"id":"new","name":"Newest"},{"id":"top","name":"Top rated"},{"id":"gems","name":"Hidden gems"}],
                "genres":{"movie":[{"id":35,"name":"Comedy"},{"id":18,"name":"Drama"},{"id":878,"name":"Science Fiction"}],"tv":[{"id":18,"name":"Drama"}]},
                "services":[{"id":8,"name":"Netflix"},{"id":337,"name":"Disney+"}],"decades":[2020,2010,1990],"ratings":[8,7,6],"region":"RO"}"""
            path == "/api/explore" -> {
                exploreQueries += request.requestUrl!!.query ?: ""
                """{"page":${request.requestUrl!!.queryParameter("page")},"totalPages":3,"items":[${cards(600 + 20 * ((request.requestUrl!!.queryParameter("page") ?: "1").toInt()), n = 20)}]}"""
            }
            path == "/api/join" -> {
                joins += request.body.readUtf8()
                """{"key":"ana-own-key","user":{"owner":false,"name":"Ana","kind":"standard","canRequest":true}}"""
            }
            path == "/api/music/home" -> """{"enabled":true,
                "newest":[${(1..6).joinToString(",") { """{"id":"al$it","name":"Album $it","artist":"Northwind Quartet","year":${2018 + it},"cover":"/music/cover/al$it?size=300"}""" }}],
                "frequent":[{"id":"al2","name":"Album 2","artist":"Northwind Quartet","cover":"/music/cover/al2?size=300"}],
                "random":[${(3..8).joinToString(",") { """{"id":"al$it","name":"Album $it","artist":"Ana Petrescu","cover":"/music/cover/al$it?size=300"}""" }}],
                "playlists":[{"id":"p1","name":"Road trip","songCount":24,"cover":"/music/cover/p1?size=300"}]}"""
            path.startsWith("/api/music/catalog/artist/") -> """{"artist":{"foreignArtistId":"art-1","name":"Northwind Quartet",
                "overview":"A folk quartet from a fishing town built on stilts.","image":"/music/cover/ar1?size=300","following":false},
                "albums":[${(1..5).joinToString(",") { """{"foreignAlbumId":"alb-$it","title":"Album $it","artist":"Northwind Quartet","year":"${2018 + it}","type":"Album","cover":"/music/cover/al$it?size=300","complete":${it == 2},"tracks":10,"tracksOnDisk":${if (it == 2) 10 else 0}}""" }}]}"""
            path == "/api/music/request" -> {
                musicRequestsSent += request.body.readUtf8()
                """{"kind":"album","id":"alb-1","state":"searching"}"""
            }
            path == "/api/music/discover" -> """{"enabled":true,
                "madeForYou":[{"id":"discovery:new-to-you","name":"New to You","subtitle":"30 tracks","cover":"/music/cover/al3?size=300"},
                              {"id":"discovery:deep-cuts","name":"Deep Cuts","subtitle":"25 tracks","cover":"/music/cover/al4?size=300"}],
                "playlists":[${listOf("10s Pop", "Pop Workout", "lofi hip-hop", "Radar Weekly", "Chill R&B").mapIndexed { i, n -> """{"id":"deezer:$i","name":"$n","subtitle":"${50 + i * 10} tracks","cover":"/music/cover/al${i + 1}?size=300"}""" }.joinToString(",")}],
                "releases":[{"foreignAlbumId":"rg-1","title":"No Punctuation","artist":"beabadoobee","foreignArtistId":"ar-b","cover":"/music/cover/al5?size=300","releaseDate":"2026-11-19"},
                            {"foreignAlbumId":"rg-2","title":"Fast Emotion","artist":"Zara Larsson","foreignArtistId":"ar-z","cover":"/music/cover/al6?size=300","releaseDate":"2099-01-10"}],
                "news":[{"title":"Kelly Lee Owens announces a two-day music festival","source":"NME","publishedAt":"2026-11-22T10:00:00Z","description":"Two days by the sea."},
                        {"title":"Shostakovich Czeched out","source":"Slipped Disc","publishedAt":"2026-11-22T09:00:00Z"}],
                "recommended":[${listOf("Summer Walker", "Sabrina Carpenter", "Shawn Mendes", "Ella Mai", "Eric Clapton").mapIndexed { i, n -> """{"id":"rec-$i","name":"$n","subtitle":"pop","image":"/music/cover/ar$i?size=300"}""" }.joinToString(",")}],
                "trending":[{"id":"tr-1","name":"Bellah Mae","subtitle":"country pop"}],
                "genres":[{"title":"Because you like alternative","artists":[{"id":"g-1","name":"Flor","subtitle":"alternative"},{"id":"g-2","name":"Nightly","subtitle":"alternative"}]}]}"""
            path.startsWith("/api/music/discover/playlist/") && path.endsWith("/get") -> {
                musicRequestsSent += "playlist:" + path
                """{"state":"saved"}"""
            }
            path.startsWith("/api/music/discover/playlist/") -> """{"id":"discovery:new-to-you","name":"New to You","curator":"Aurral",
                "cover":"/music/cover/al3?size=300","total":5,"owned":2,"saved":false,"songs":[
                {"id":"aurral:1","title":"Owned song","artist":"Flor","duration":201,"stream":"/music/aurral-audio/api/library/stream/5/1"},
                {"id":"aurral:2","title":"Another owned","artist":"Nightly","duration":187,"stream":"/music/aurral-audio/api/library/stream/5/2"},
                {"id":"aurral:3","title":"Not yet downloaded","artist":"Ella Mai","duration":30,"stream":"/music/aurral-audio/api/deezer/preview?artist=x","preview":true}]}"""
            path.startsWith("/api/music/album/") -> """{"id":"al1","name":"Northern Songs","artist":"Northwind Quartet","artistId":"ar1","year":2024,
                "cover":"/music/cover/al1?size=300","songs":[${(1..9).joinToString(",") { """{"id":"s$it","title":"Song number $it","artist":"Northwind Quartet","album":"Northern Songs","track":$it,"duration":${180 + it * 7},"cover":"/music/cover/al1?size=300"}""" }}]}"""
            path.startsWith("/api/music/lyrics/") -> """{"synced":true,"lines":[{"start":0,"text":"First light over the harbor"},
                {"start":4000,"text":"Ships that never came back"},{"start":8000,"text":"Sing it slow, sing it low"},
                {"start":12000,"text":"Northern lights, show me home"},{"start":16000,"text":"Till the morning comes"}]}"""
            path == "/api/live/channels" -> """{"enabled":true,"channels":[
                {"id":"c1","number":1,"name":"TVR 1","logo":null,
                 "now":{"title":"Telejurnal","description":"Știrile serii.","start":${now() - 900},"stop":${now() + 900}},
                 "next":{"title":"Film: Moromeții","start":${now() + 900},"stop":${now() + 7200}}},
                {"id":"c2","number":2,"name":"Pro TV","logo":null,
                 "now":{"title":"Las Fierbinți","start":${now() - 300},"stop":${now() + 1500}}},
                {"id":"c12","number":12,"name":"Digi 24","logo":null,
                 "now":{"title":"Breaking news","start":${now() - 60},"stop":${now() + 3540}}}]}"""
            path.startsWith("/api/live/schedule/") -> """{"events":[
                {"title":"Telejurnal","description":"Știrile serii.","start":${now() - 900},"stop":${now() + 900}},
                {"title":"Film: Moromeții","start":${now() + 900},"stop":${now() + 7200}},
                {"title":"Sport","start":${now() + 7200},"stop":${now() + 9000}}]}"""
            path.startsWith("/api/requests") -> if (!withRequests) """{"requests":[]}""" else """{"requests":[
                {"type":"movie","tmdbId":301,"title":"Northern Lights","year":2025,"fanart":"${art("fanart", 1)}","by":"Ana",
                 "at":${System.currentTimeMillis() / 1000 - 600},"state":"downloading","status":"Downloading 42%","progress":0.42},
                {"type":"series","tvdbId":9201,"title":"The Glass Harbor","year":2023,"fanart":"${art("fanart", 3)}","by":"Mihai",
                 "at":${System.currentTimeMillis() / 1000 - 7200},"seasons":[1],"state":"ready","status":"All 6 episodes ready","progress":1.0}]}"""
            path.startsWith("/api/series/") -> """{"tvdbId":9201,"title":"The Glass Harbor","year":2023,"network":"Northwind",
                "rating":8.4,"genres":["Drama","Mystery"],"inLibrary":true,
                "overview":"In a fishing town built on stilts, a harbor master keeps a ledger of every ship that never came back.",
                "fanart":"${art("fanart", 3)}","poster":"${art("poster", 3)}","tmdbId":1399,
                "seasons":[{"seasonNumber":1,"episodes":[${(1..6).joinToString(",") {
                    """{"id":${700 + it},"seasonNumber":1,"episodeNumber":$it,"title":"Chapter $it","overview":"The tide brings back something that was supposed to stay lost.","hasFile":${it < 3},"downloading":${it == 3},"still":"${art("still", it)}"}"""
                }}]},{"seasonNumber":2,"episodes":[]},{"seasonNumber":3,"episodes":[]}]}"""
            path.endsWith("/releases") -> """{"releases":[
                {"guid":"a","indexerId":1,"indexer":"TorrentIndex","title":"Northern.Lights.2025.2160p.WEB-DL.DDP5.1.HDR.H.265","size":17179869184,"seeders":412,"leechers":33,"quality":"WEBDL-2160p","protocol":"torrent","languages":["English"],"approved":true},
                {"guid":"b","indexerId":1,"indexer":"TorrentIndex","title":"Northern.Lights.2025.1080p.WEB-DL.DDP5.1.H.264","size":6442450944,"seeders":231,"leechers":12,"quality":"WEBDL-1080p","protocol":"torrent","languages":["English"],"approved":true},
                {"guid":"c","indexerId":2,"indexer":"OpenTracker","title":"Northern.Lights.2025.1080p.BluRay.x264","size":10737418240,"seeders":64,"leechers":5,"quality":"Bluray-1080p","protocol":"torrent","languages":["English"],"approved":true},
                {"guid":"d","indexerId":2,"indexer":"OpenTracker","title":"Northern.Lights.2025.720p.CAM","size":1288490188,"seeders":3,"leechers":40,"quality":"CAM","protocol":"torrent","languages":["English"],"approved":false,"rejections":["CAM is not wanted in profile"]}
                ]}"""
            else -> return MockResponse().setResponseCode(404).setBody("""{"detail":"not found"}""")
        }
        val r = MockResponse().setHeader("Content-Type", "application/json").setBody(json)
        if (slowExtras && (path.startsWith("/api/requests") || path.endsWith("/next")))
            r.setSocketPolicy(okhttp3.mockwebserver.SocketPolicy.NO_RESPONSE) // hangs: never answers
        // Rows on detail pages come from TMDB through the bridge: on a real network they take a moment.
        val rowPath = request.path ?: ""
        if (rowDelayMs > 0 && listOf("/api/person/", "/api/more/", "/api/reviews/", "/api/similar/").any { rowPath.startsWith(it) })
            r.setBodyDelay(rowDelayMs, java.util.concurrent.TimeUnit.MILLISECONDS)
        return r
    }
}
