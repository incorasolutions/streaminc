package com.streaminc.desktop

import com.streaminc.tv.data.Api
import com.streaminc.tv.data.Pairing
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.Prefs
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

/** Transcoding for slow connections: every app (shared core) asks for the bridge's smaller copy as Control says. */
class TranscodeTest {
    @get:Rule val tmp = TemporaryFolder()

    @Test fun streamFollowsControlAtHomeAndAway() {
        val prefs = Prefs(DesktopStore(File(tmp.root, "t.properties")))
        val api = Api(prefs)
        val movie = PlayTarget(kind = "movie", id = 603, title = "The Matrix")
        check(api.streamPath(movie) == "/stream/movie/603")                            // an older bridge: the file
        Pairing.learnRemote(prefs, Json.parseToJsonElement(
            """{"secure":{"port":8788},"features":{"audioLanguage":"ru"},"transcode":{"home":0,"away":2000}}""") as JsonObject)
        check(api.streamPath(movie) == "/stream/movie/603") { api.streamPath(movie) }   // at home: the original
        prefs.secureOn = true; prefs.activeHost = "myhome.example.com"; prefs.lastRoute = "away"
        check(api.streamPath(movie) == "/stream/movie/603/hls/2000.ru/index.m3u8") { api.streamPath(movie) }
        check(api.transcoded(movie))
        check(api.streamPath(movie.copy(burn = true)) == "/stream/burn/movie/603/hls/2000.ru/index.m3u8")
        prefs.audioLanguage = "en"                                                       // this device's own choice
        check(api.streamPath(movie).endsWith("/hls/2000.en/index.m3u8"))
    }
}
