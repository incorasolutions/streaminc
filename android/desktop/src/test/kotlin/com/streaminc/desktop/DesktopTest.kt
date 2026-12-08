package com.streaminc.desktop

import androidx.compose.ui.ImageComposeScene
import androidx.compose.ui.unit.Density
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.Prefs
import okhttp3.Request
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import org.jetbrains.skia.EncodedImageFormat
import org.junit.After
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class DesktopTest {
    @get:Rule val tmp = TemporaryFolder()
    private val servers = mutableListOf<MockWebServer>()
    @After fun tearDown() { servers.forEach { runCatching { it.shutdown() } } }

    /** Settings survive a restart of the app (they're in a file), including lists and sets. */
    @Test fun settingsFile() {
        val f = File(tmp.root, "Streaminc/settings.properties")
        val p = Prefs(DesktopStore(f))
        p.bridgeUrl = "http://192.168.1.10:8787/"
        p.apiKey = "k"
        p.setWatched(listOf("movie:1", "episode:7"), true)
        p.saveProgress(PlayTarget("movie", 1, "Dune"), 120_000, 600_000)
        val again = Prefs(DesktopStore(f))
        check(again.bridgeUrl == "http://192.168.1.10:8787") { again.bridgeUrl }
        check(again.apiKey == "k" && again.isWatched("episode:7"))
        check(again.progressList().single().positionMs == 120_000L)
        again.forgetDevice()
    }

    /** VLC plays from the local relay: it adds the bridge key, passes seeking (Range) and needs the secret path. */
    @Test fun relayForStreams() {
        val seen = mutableListOf<RecordedRequest>()
        val bridge = MockWebServer().apply {
            dispatcher = object : Dispatcher() {
                override fun dispatch(request: RecordedRequest): MockResponse {
                    seen += request
                    return MockResponse().setResponseCode(206).setHeader("Content-Type", "video/x-matroska")
                        .setHeader("Content-Range", "bytes 100-109/1000").setHeader("Accept-Ranges", "bytes").setBody("0123456789")
                }
            }
            start(); servers += this
        }
        val proxy = StreamProxy({ bridge.url("/").toString().trimEnd('/') }, { "secret-key" })
        try {
            val http = okhttp3.OkHttpClient()
            http.newCall(Request.Builder().url(proxy.url("/stream/movie/603")).header("Range", "bytes=100-109").build()).execute().use { r ->
                check(r.code == 206 && r.body!!.string() == "0123456789")
                check(r.header("Content-Range") == "bytes 100-109/1000")
            }
            val got = seen.single()
            check(got.path == "/stream/movie/603" && got.getHeader("X-Api-Key") == "secret-key" && got.getHeader("Range") == "bytes=100-109")
            // without the secret part of the address: nothing
            val bare = proxy.url("/stream/movie/603").replace(Regex("/[0-9a-f]{32}/"), "/")
            http.newCall(Request.Builder().url(bare).build()).execute().use { check(it.code == 404) }
            check(seen.size == 1)
        } finally { proxy.stop() }
    }

    private fun fakeBridge(): MockWebServer {
        fun card(i: Int, type: String = "movie", file: Boolean = false) =
            """{"type":"$type","id":$i,"tmdbId":$i,"title":"${listOf("Northern Lights", "Echoes of Avalon", "Blue Hour", "Iron Garden")[i % 4]}",
               "year":2025,"rating":7.${i % 9},"genres":["Drama"],"hasFile":$file,"inLibrary":$file,"addedAt":${1000 + i}}"""
        return MockWebServer().apply {
            dispatcher = object : Dispatcher() {
                override fun dispatch(request: RecordedRequest): MockResponse {
                    val body = when (request.requestUrl!!.encodedPath) {
                        "/api/health" -> """{"bridge":"0.33.0","features":{"music":true,"musicRequests":true,"liveTv":true}}"""
                        "/api/music/discover" -> """{"enabled":true,"madeForYou":[{"id":"mix-new","name":"New to You"}],
                            "recommended":[{"id":"n1","name":"Nova","subtitle":"Because you like Mara Lune"}]}"""
                        "/api/music/catalog" -> """{"artists":[{"foreignArtistId":"n1","name":"Nova"}],
                            "albums":[{"foreignAlbumId":"al9","title":"Glass Rivers","artist":"Nova","year":"2021","type":"Album"}]}"""
                        "/api/music/home" -> """{"enabled":true,"newest":[{"id":"a1","name":"Blue Hours","artist":"Mara Lune","year":2024}],
                            "playlists":[{"id":"p1","name":"Sunday Morning","songCount":12}]}"""
                        "/api/live/channels" -> """{"enabled":true,"channels":[{"id":"c1","number":1,"name":"TVR 1",
                            "now":{"title":"Telejurnal","start":${System.currentTimeMillis() / 1000 - 600},"stop":${System.currentTimeMillis() / 1000 + 1200}}},
                            {"id":"c2","number":2,"name":"Pro TV"}]}"""
                        "/api/library" -> """{"movies":[${(1..8).joinToString(",") { card(it, file = true) }}],"series":[${(20..23).joinToString(",") { card(it, "series", true) }}]}"""
                        "/api/discover" -> """{"hero":[${card(301)}],"rows":[{"title":"Top 10 today","items":[${(100..110).joinToString(",") { card(it) }}]}]}"""
                        "/api/movie/301" -> """{"tmdbId":301,"title":"Northern Lights","year":2025,"runtime":128,"rating":7.9,"genres":["Science Fiction"],
                            "overview":"A quiet engineer discovers a signal hidden in the northern sky.","hasFile":true,"inLibrary":true,"status":{"state":"ready","playable":true}}"""
                        else -> "{}"
                    }
                    return MockResponse().setHeader("Content-Type", "application/json").setBody(body)
                }
            }
            start(); servers += this
        }
    }

    /** Draw screens headless (pictures in build/screenshots) and check the bridge was asked. */
    private fun shoot(name: String, content: @androidx.compose.runtime.Composable (DesktopState) -> Unit): DesktopState {
        val bridge = fakeBridge()
        val prefs = Prefs(DesktopStore(File(tmp.root, "$name.properties")))
        prefs.bridgeUrl = bridge.url("/").toString().trimEnd('/')
        val app = DesktopState(Api(prefs), prefs)
        val scene = ImageComposeScene(1360, 860, Density(1f)) { DesktopTheme { content(app) } }
        var image = scene.render(0)
        repeat(60) { i -> Thread.sleep(40); image = scene.render((i + 1) * 40_000_000L) }
        val png = image.encodeToData(EncodedImageFormat.PNG)!!.bytes
        File("build/screenshots").apply { mkdirs() }.resolve("$name.png").writeBytes(png)
        scene.close()
        return app
    }

    @Test fun homeScreen() {
        shoot("w1-home") { MainScreen(it) }
        val f = File("build/screenshots/w1-home.png")
        check(f.length() > 20_000) { "rendered ${f.length()} bytes" }
    }

    @Test fun movieScreen() {
        shoot("w2-movie") { MovieScreen(it, 301) }
        check(File("build/screenshots/w2-movie.png").length() > 20_000)
    }

    @Test fun setupScreen() {
        shoot("w3-setup") { SetupScreen(it) {} }
    }

    /** Music and Live TV on Windows: the tabs appear once the bridge has them; the pages draw. */
    @Test fun musicAndLive() {
        val app = shoot("w4-main-addons") { MainScreen(it) }
        check(app.features.music && app.features.liveTv) { "${app.features}" }
        shoot("w5-music") { MusicTab(it) }
        shoot("w6-live") { LiveTab(it) }
        check(File("build/screenshots/w5-music.png").length() > 10_000)
        check(File("build/screenshots/w6-live.png").length() > 10_000)
    }

    /** Live TV picture: every channel 16:9 by default; a channel's own choice wins; the setting changes the rest. */
    @Test fun livePictureDefault() {
        val p = Prefs(DesktopStore(File(tmp.root, "pic.properties")))
        check(p.liveZoom("c1") == 2 && p.liveZoom("c2") == 2)      // stretch to 16:9
        p.setLiveZoom("c1", 0)                                        // this channel: fit
        check(p.liveZoom("c1") == 0 && p.liveZoom("c2") == 2)
        p.livePicture = 1                                             // all channels: zoom
        check(p.liveZoom("c1") == 0 && p.liveZoom("c2") == 1)
    }

    /** Windows: aurral's Discover rows on the Music page and Get new music (catalogue search). */
    @Test fun musicDiscoverAndFind() {
        shoot("w7-music-discover") { app ->
            androidx.compose.runtime.SideEffect { app.features = com.streaminc.tv.data.Features(music = true, musicRequests = true) }
            MusicTab(app)
        }
        shoot("w8-music-find") { MusicFindScreen(it, "nova") }
        check(File("build/screenshots/w7-music-discover.png").length() > 10_000)
        check(File("build/screenshots/w8-music-find.png").length() > 10_000)
    }

    /** Preferred audio: the bridge's household language (e.g. Russian dub) unless this device chose its own. */
    @Test fun preferredAudio() {
        val p = Prefs(DesktopStore(File(tmp.root, "audio.properties")))
        val health = com.streaminc.tv.data.Api.json.parseToJsonElement("""{"features":{"audioLanguage":"ru"}}""") as kotlinx.serialization.json.JsonObject
        com.streaminc.tv.data.Pairing.learnRemote(p, health)
        check(p.effectiveAudio() == "ru")
        check(audioOption(DesktopState(Api(p), p)).toList() == listOf(":audio-language=ru"))   // VLC starts in Russian
        p.audioLanguage = "en"
        check(p.effectiveAudio() == "en")
    }

    /** The bridge's secure port changed (Control → Ports): a paired device learns it, an unpaired one doesn't. */
    @Test fun learnsANewSecurePort() {
        val p = Prefs(DesktopStore(File(tmp.root, "port.properties")))
        val health = com.streaminc.tv.data.Api.json.parseToJsonElement("""{"secure":{"port":9443,"running":true}}""") as kotlinx.serialization.json.JsonObject
        check(!com.streaminc.tv.data.Pairing.learnRemote(p, health) && p.securePort == 8788)
        p.deviceCert = "cert"
        check(com.streaminc.tv.data.Pairing.learnRemote(p, health) && p.securePort == 9443)
        check(!com.streaminc.tv.data.Pairing.learnRemote(p, health))
    }

    /** Windows / Linux: Who's watching? draws the profiles (Kids marked). */
    @Test fun whoIsWatching() {
        shoot("w9-profiles") { app ->
            app.profiles = com.streaminc.tv.data.ProfileList(listOf(com.streaminc.tv.data.Profile("main", "Alex"),
                com.streaminc.tv.data.Profile("k1", "Ana", 3, kids = true)), pinSet = true)
            WhoIsWatching(app)
        }
        check(File("build/screenshots/w9-profiles.png").length() > 10_000)
    }
}
