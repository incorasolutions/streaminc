package com.streaminc.tablet

import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.compose.runtime.Composable
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.navigation.compose.rememberNavController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.test.core.app.ApplicationProvider
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.Prefs
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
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

/** Phone screens rendered on the JVM against a fake bridge (pictures in build/screenshots). */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w1280dp-h800dp-land-xhdpi")   // a 10-11" tablet in landscape
class TabletScreenshotTest {
    @get:Rule val rule = createAndroidComposeRule<ComponentActivity>()
    private lateinit var server: MockWebServer
    private val prefs = Prefs(ApplicationProvider.getApplicationContext<android.content.Context>())
    private val requests = java.util.Collections.synchronizedList(mutableListOf<String>())
    /** Profile header of each request ("" = none). */
    private val profileHeaders = java.util.Collections.synchronizedList(mutableListOf<String>())
    @Volatile private var twoProfiles = false

    private fun card(i: Int, type: String = "movie", hasFile: Boolean = false) =
        """{"type":"$type","id":$i,"tmdbId":$i,"title":"${titles[i % titles.size]}","year":2025,"rating":7.${i % 9},
            "genres":["Drama"],"hasFile":$hasFile,"inLibrary":$hasFile,"addedAt":${1000 + i}}"""
    private val titles = listOf("Northern Lights", "Echoes of Avalon", "The Quiet Planet", "Saltwater Kings", "Blue Hour", "Iron Garden")

    @Before fun setUp() {
        server = MockWebServer()
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val path = request.requestUrl!!.encodedPath
                requests += request.method + " " + path
                profileHeaders += request.getHeader("X-Streaminc-Profile") ?: ""
                val body = when {
                    path == "/api/profiles" -> if (twoProfiles) """{"pinSet":true,"current":{"id":"main","name":"Alex"},"profiles":[
                        {"id":"main","name":"Alex","color":0},{"id":"k1","name":"Ana","color":3,"kids":true}]}"""
                        else """{"pinSet":false,"current":{"id":"main","name":"Me"},"profiles":[{"id":"main","name":"Me"}]}"""
                    path == "/api/watch" -> """{"marks":{},"progress":{}}"""
                    path == "/api/health" -> """{"bridge":"0.28.0","features":{"requests":true,"music":true,"musicRequests":true,"liveTv":true}}"""
                    path == "/api/music/home" -> """{"enabled":true,"newest":[{"id":"a1","name":"Blue Hours","artist":"Mara Lune","year":2024}],
                        "frequent":[{"id":"a2","name":"Night Drive","artist":"The Lanterns"}],
                        "playlists":[{"id":"p1","name":"Sunday Morning","songCount":12}]}"""
                    path == "/api/music/discover" -> """{"enabled":true,
                        "madeForYou":[{"id":"mix-new","name":"New to You","subtitle":"Fresh picks"}],
                        "playlists":[{"id":"dz-1","name":"10s Pop","subtitle":"Deezer"}],
                        "releases":[{"foreignAlbumId":"r1","title":"Future Echoes","artist":"Nova","foreignArtistId":"n1","releaseDate":"2099-01-01"}],
                        "news":[{"title":"Nova announces a world tour","description":"Nova will tour 40 cities next year.","source":"Pitchfork"}],
                        "recommended":[{"id":"n1","name":"Nova","subtitle":"Because you like Mara Lune"}]}"""
                    path == "/api/meta/movie/301" -> """{"tmdbId":301,"cast":[{"id":11,"name":"Ana Ionescu","role":"Mira"},{"id":12,"name":"Tom Hale","role":"Dr. Voss"}],
                        "crew":[{"id":10,"name":"Lena Ward","role":"Director"}]}"""
                    path == "/api/person/11" -> """{"id":11,"name":"Ana Ionescu","biography":"Actress from Cluj.","department":"Acting","knownFor":[]}"""
                    path == "/api/music/catalog" -> """{"artists":[{"foreignArtistId":"n1","name":"Nova"}],
                        "albums":[{"foreignAlbumId":"al9","title":"Glass Rivers","artist":"Nova","year":"2021","type":"Album"}]}"""
                    path == "/api/music/request" -> """{"kind":"album","id":"al9","title":"Glass Rivers","state":"requested"}"""
                    path == "/api/music/requests" -> """{"requests":[{"kind":"album","id":"al8","title":"Paper Suns","artist":"Nova","state":"downloading","status":"40%"}]}"""
                    path == "/api/music/album/a1" -> """{"id":"a1","name":"Blue Hours","artist":"Mara Lune","artistId":"r1","year":2024,
                        "songs":[{"id":"s1","title":"Paper Moon","artist":"Mara Lune","album":"Blue Hours","track":1,"duration":214},
                                 {"id":"s2","title":"Harbour Lights","artist":"Mara Lune","album":"Blue Hours","track":2,"duration":187}]}"""
                    path == "/api/live/channels" -> """{"enabled":true,"channels":[
                        {"id":"c1","number":1,"name":"TVR 1","now":{"title":"Telejurnal","start":${System.currentTimeMillis() / 1000 - 600},"stop":${System.currentTimeMillis() / 1000 + 1200}},
                         "next":{"title":"Film: Moromeții","start":${System.currentTimeMillis() / 1000 + 1200},"stop":${System.currentTimeMillis() / 1000 + 7200}}},
                        {"id":"c2","number":2,"name":"Pro TV"}]}"""
                    path == "/api/library" -> """{"movies":[${(1..6).joinToString(",") { card(it, hasFile = true) }}],
                        "series":[${(20..24).joinToString(",") { card(it, "series", true) }}]}"""
                    path == "/api/discover" -> """{"hero":[${card(301)}],"rows":[{"title":"Top 10 today","subtitle":"What everyone is watching",
                        "items":[${(100..110).joinToString(",") { card(it) }}]}]}"""
                    path == "/api/movie/301" -> """{"tmdbId":301,"title":"Northern Lights","year":2025,"runtime":128,"rating":7.9,
                        "genres":["Science Fiction","Drama"],"overview":"A quiet engineer discovers a signal hidden in the northern sky.",
                        "hasFile":false,"inLibrary":true,"status":{"state":"none"}}"""
                    path == "/api/movie/302" -> """{"tmdbId":302,"title":"Iron Garden","year":2025,"hasFile":true,"inLibrary":true,
                        "status":{"state":"ready","playable":true}}"""
                    path == "/api/movie/301/auto" -> """{"ok":true}"""
                    path == "/api/movie/301/releases" -> """{"limit":"720p–1080p","hidden":2,"releases":[
                        {"guid":"g1","indexerId":1,"indexer":"1337x","title":"Northern.Lights.2025.1080p.WEB-DL","size":4200000000,"seeders":120,"quality":"WEBDL-1080p","protocol":"torrent","approved":true},
                        {"guid":"g2","indexerId":1,"indexer":"YTS","title":"Northern.Lights.2025.720p.BluRay","size":1100000000,"seeders":300,"quality":"Bluray-720p","protocol":"torrent","approved":true},
                        {"guid":"g3","indexerId":1,"indexer":"Rutor","title":"Northern.Lights.2025.1080p.WEB.RUS.MVO","size":3100000000,"seeders":40,"quality":"WEBDL-1080p","protocol":"torrent","approved":true,
                         "audio":["Russian","English"],"dubbed":true,"preferredAudio":true}]}"""
                    path == "/api/movie/301/grab" -> """{"ok":true}"""
                    path == "/api/series/20" -> """{"tvdbId":20,"title":"The Glass Harbor","year":2023,"network":"Northwind","inLibrary":true,
                        "overview":"In a fishing town built on stilts…","seasons":[{"seasonNumber":1,"episodes":[
                        ${(1..5).joinToString(",") { """{"id":${700 + it},"seasonNumber":1,"episodeNumber":$it,"title":"Chapter $it","hasFile":${it < 3},"downloading":${it == 3}}""" }}]},
                        {"seasonNumber":2,"episodes":[]}]}"""
                    path == "/api/explore/options" -> """{"sorts":[{"id":"popular","name":"Popular"},{"id":"new","name":"Newest"}],
                        "genres":{"movie":[{"id":35,"name":"Comedy"}],"tv":[]},"services":[{"id":8,"name":"Netflix"}],"decades":[],"ratings":[]}"""
                    path == "/api/explore" -> """{"page":1,"totalPages":1,"items":[${(200..208).joinToString(",") { card(it) }}]}"""
                    path.startsWith("/api/") && path.endsWith("/status") -> """{"state":"searching"}"""
                    else -> "{}"
                }
                return MockResponse().setHeader("Content-Type", "application/json").setBody(body)
            }
        }
        server.start()
        prefs.bridgeUrl = server.url("/").toString().trimEnd('/')
        prefs.apiKey = ""
    }

    @After fun tearDown() = server.shutdown()

    private fun frames(n: Int) = repeat(n) { rule.mainClock.advanceTimeByFrame(); shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(30) }

    private fun shoot(name: String, content: @Composable (PhoneState) -> Unit): PhoneState {
        rule.mainClock.autoAdvance = false
        var state: PhoneState? = null
        rule.setContent {
            PhoneTheme {
                val nav = rememberNavController()
                val app = androidx.compose.runtime.remember { PhoneState(Api(prefs), prefs, nav) }
                state = app
                NavHost(nav, startDestination = "screen") {
                    composable("screen") { content(app) }
                    composable("prepare/{t}") { PrepareScreen(app, PhoneState.dec(it.arguments?.getString("t"))) }
                    composable("movie/{id}") { MovieScreen(app, it.arguments!!.getString("id")!!.toInt()) }
                    composable("releases/{t}") { ReleasesScreen(app, PhoneState.dec(it.arguments?.getString("t"))) }
                    composable("music-album/{id}") { MusicTracksScreen(app, it.arguments!!.getString("id")!!, playlist = false) }
                    composable("person/{id}") { PersonScreen(app, it.arguments!!.getString("id")!!.toInt()) }
                }
            }
        }
        frames(80)
        val view = rule.activity.window.decorView
        val bmp = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
        view.draw(Canvas(bmp))
        File("build/screenshots").apply { mkdirs() }.resolve("$name.png").outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
        return state!!
    }

    @Test fun setup() {
        shoot("t1-setup") { SetupScreen(it) {} }
        rule.onNodeWithText("Connect").assertExists()
        rule.onNodeWithText("…or an invite code (e.g. K7Q2-9MXA)").assertExists()
    }

    @Test fun home() {
        shoot("t2-home") { MainScreen(it) }
        rule.onNodeWithText("Recently added").assertExists()
        rule.onNodeWithText("Discover").assertExists()   // bottom navigation
    }

    @Test fun movieDownloadAndPlay() {
        val st = shoot("t3-movie") { MovieScreen(it, 301) }
        rule.mainClock.autoAdvance = true   // let the screen transition run on the normal clock
        rule.onNodeWithText("↓  Download & play").performClick()
        rule.waitUntil(10_000) {
            rule.onAllNodes(androidx.compose.ui.test.hasText("Looking for a good release…")).fetchSemanticsNodes().isNotEmpty()
        }
        check(requests.any { it == "POST /api/movie/301/auto" }) { "$requests" }
        check(st.nav.currentBackStackEntry?.destination?.route == "prepare/{t}")
    }

    /** Choose release: only what the bridge allows (720p–1080p), tap one, it downloads and the waiting screen opens. */
    @Test fun chooseRelease() {
        val st = shoot("t7-releases") { ReleasesScreen(it, com.streaminc.tv.data.PlayTarget("movie", 301, "Northern Lights")) }
        rule.onNodeWithText("Only 720p–1080p · 2 others hidden").assertExists()
        rule.onNodeWithText("🔊 Russian, English · dub / voice-over · ★ your audio language").assertExists()
        rule.mainClock.autoAdvance = true
        rule.onNodeWithText("Northern.Lights.2025.1080p.WEB-DL").performClick()
        rule.waitUntil(20_000) { requests.any { it == "POST /api/movie/301/grab" } }
        rule.waitUntil(20_000) { shadowOf(Looper.getMainLooper()).idle(); st.nav.currentBackStackEntry?.destination?.route == "prepare/{t}" }
    }

    @Test fun series() {
        shoot("t4-series") { SeriesScreen(it, 20, byTmdb = false) }
        rule.onNodeWithText("1. Chapter 1").assertExists()
        rule.onNodeWithText("↓ Downloading").assertExists()
        rule.onNodeWithText("Season 2").assertExists()
    }

    @Test fun discover() {
        shoot("t5-discover") { DiscoverTab(it) }
        var shown = false
        repeat(200) {   // options and the first page load in the background (slower when the machine is busy)
            if (!shown) { shown = rule.onAllNodes(androidx.compose.ui.test.hasText("Popular on Netflix")).fetchSemanticsNodes().isNotEmpty(); if (!shown) frames(1) }
        }
        check(shown) { "filters not shown" }
        check(requests.any { it == "GET /api/explore" })
    }

    @Test fun settings() {
        shoot("t6-settings") { SettingsTab(it) }
        rule.onNodeWithText("Pair again").assertExists()
        rule.onNodeWithText("Plain connection: update the bridge for the secure connection.").assertExists()
    }

    /** Music add-on on the phone: home rows, an album, playing shows the mini player above the tabs. */
    @Test fun music() {
        val st = shoot("t8-music") { androidx.compose.runtime.SideEffect { it.features = com.streaminc.tv.data.Features(music = true, musicRequests = true) }; MusicTab(it) }
        rule.onNodeWithText("Recently added").assertExists()
        // aurral's Discover rows (the aurral key is set): Made for you comes in the background
        rule.mainClock.autoAdvance = true
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("New to You")).fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("Made for you").assertExists()
        rule.mainClock.autoAdvance = false
        rule.mainClock.autoAdvance = true
        rule.runOnUiThread { st.nav.navigate("music-album/a1") }
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Paper Moon")).fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("Paper Moon").performClick()
        rule.waitUntil(10_000) { st.music.current?.id == "s1" }
    }

    @Test fun liveTv() {
        shoot("t9-live") { LiveTab(it) }
        rule.onNodeWithText("1  TVR 1").assertExists()
        rule.onNodeWithText("Telejurnal", substring = true).assertExists()
        rule.onNodeWithText("Film: Moromeții", substring = true).assertExists()
    }

    /** Music and Live TV tabs appear once the bridge says they're set up. */
    @Test fun tabsForAddOns() {
        shoot("t10-tabs") { MainScreen(it) }
        rule.mainClock.autoAdvance = true
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Live TV")).fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("Music").assertExists()
    }

    /** The channel list over a live channel closes again: ✕, Back, or picking a channel. */
    @Test fun liveChannelListCloses() {
        shoot("t11-live-list") { LivePlayerScreen(it, "c1") }
        rule.mainClock.autoAdvance = true
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Channels")).fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("Channels").performClick()
        rule.waitUntil(5_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Schedule", substring = true)).fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("✕").performClick()
        rule.waitUntil(5_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Schedule", substring = true)).fetchSemanticsNodes().isEmpty() }
        // again, and close it with Back
        rule.onNodeWithText("Channels").performClick()
        rule.waitUntil(5_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Schedule", substring = true)).fetchSemanticsNodes().isNotEmpty() }
        rule.runOnUiThread { rule.activity.onBackPressedDispatcher.onBackPressed() }
        rule.waitUntil(5_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Schedule", substring = true)).fetchSemanticsNodes().isEmpty() }
    }

    /** On the server (or downloading): no "Choose release" (never a second copy); not there yet: it's offered. */
    @Test fun noReleaseChoiceWhenOnServer() {
        shoot("t12-movie-on-server") { MovieScreen(it, 302) }
        rule.onNodeWithText("▶  Play").assertExists()
        check(rule.onAllNodes(androidx.compose.ui.test.hasText("☰  Choose release")).fetchSemanticsNodes().isEmpty()) { "Choose release shown" }
    }

    @Test fun releaseChoiceWhenNotThere() {
        shoot("t13-movie-new") { MovieScreen(it, 301) }
        rule.onNodeWithText("☰  Choose release").assertExists()
    }

    /** Cast & crew on a movie page: Directed by, Starring and the people; tap one = their page. */
    @Test fun castAndCrew() {
        val st = shoot("tx-cast") { MovieScreen(it, 301) }
        rule.mainClock.autoAdvance = true
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Cast & crew")).fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("Directed by").assertExists()
        rule.onNodeWithText("Ana Ionescu, Tom Hale").assertExists()
        rule.runOnUiThread { st.nav.navigate("person/11") }
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Actress from Cluj.")).fetchSemanticsNodes().isNotEmpty() }
    }

    /** aurral Artist news: tapping a story shows its summary. */
    @Test fun discoverNewsSummary() {
        shoot("tx-music-news") { NewsRow(it, listOf(com.streaminc.tv.data.DiscoverNews("Nova announces a world tour", "Nova will tour 40 cities next year.", "Pitchfork"))) }
        rule.mainClock.autoAdvance = true
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Nova announces a world tour")).fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("Nova announces a world tour").performClick()
        rule.waitUntil(5_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Nova will tour 40 cities next year.")).fetchSemanticsNodes().isNotEmpty() }
    }

    /** Get new music: search aurral's catalogue, Get album sends the request to the bridge. */
    @Test fun getNewMusic() {
        shoot("tx-music-find") { MusicFindScreen(it, "nova") }
        rule.mainClock.autoAdvance = true
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Glass Rivers")).fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("Get album").performClick()
        rule.waitUntil(10_000) { requests.any { it == "POST /api/music/request" } }
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("… Requested")).fetchSemanticsNodes().isNotEmpty() }
    }

    /** What you asked aurral for shows on the Music page with its progress. */
    @Test fun requestedRow() {
        shoot("tx-music-requested") { androidx.compose.runtime.SideEffect { it.features = com.streaminc.tv.data.Features(music = true, musicRequests = true) }; RequestedRow(it) }
        rule.mainClock.autoAdvance = true
        rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Paper Suns")).fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("↓ 40%").assertExists()
    }

    /** Two profiles: Who's watching? at start; picking the Kids one sends that profile with every request. */
    @Test fun whoIsWatching() {
        twoProfiles = true
        prefs.profileId = ""; prefs.profileKids = false
        try {
            shoot("tx-profiles") { MainScreen(it) }
            rule.mainClock.autoAdvance = true
            rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Who's watching?")).fetchSemanticsNodes().isNotEmpty() }
            rule.onNodeWithText("Ana").performClick()
            rule.waitUntil(10_000) { prefs.profileId == "k1" && prefs.profileKids }
            rule.waitUntil(10_000) { profileHeaders.contains("k1") }   // the bridge now gets the Kids profile
            rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Who's watching?")).fetchSemanticsNodes().isEmpty() }
        } finally { twoProfiles = false; prefs.profileId = ""; prefs.profileKids = false; prefs.profileName = "" }
    }

    /** A profile added on another device shows up when you open Switch (the list comes fresh from the bridge). */
    @Test fun profilesFromOtherDevices() {
        twoProfiles = false
        try {
            shoot("tx-profiles-sync") { app -> if (app.choosingProfile) WhoIsWatching(app) else SettingsTab(app) }
            rule.mainClock.autoAdvance = true
            rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Switch")).fetchSemanticsNodes().isNotEmpty() }
            twoProfiles = true                                        // "Ana" was just added on the TV
            rule.onNodeWithText("Switch").performClick()
            rule.waitUntil(10_000) { rule.onAllNodes(androidx.compose.ui.test.hasText("Ana")).fetchSemanticsNodes().isNotEmpty() }
        } finally { twoProfiles = false }
    }
}
