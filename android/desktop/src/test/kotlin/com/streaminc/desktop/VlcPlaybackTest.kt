package com.streaminc.desktop

import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okio.Buffer
import org.junit.Assume
import org.junit.Test
import uk.co.caprica.vlcj.factory.MediaPlayerFactory

/**
 * Real VLC playing a real video through the relay, from a "bridge" that wants the key and serves byte ranges
 * (like the real one). Runs wherever VLC is installed (skipped otherwise).
 */
class VlcPlaybackTest {
    @Test fun vlcPlaysAndSeeksThroughTheRelay() {
        Assume.assumeTrue("VLC not installed", vlcFound)
        val video = javaClass.getResource("/sample.mkv")!!.readBytes()
        val ranges = java.util.Collections.synchronizedList(mutableListOf<String>())
        val bridge = MockWebServer().apply {
            dispatcher = object : Dispatcher() {
                override fun dispatch(request: RecordedRequest): MockResponse {
                    if (request.getHeader("X-Api-Key") != "k") return MockResponse().setResponseCode(401)
                    val range = request.getHeader("Range")
                    ranges += range ?: "none"
                    val m = range?.let { Regex("bytes=(\\d+)-(\\d*)").find(it) }
                    val start = m?.groupValues?.get(1)?.toInt() ?: 0
                    val end = m?.groupValues?.get(2)?.takeIf { it.isNotEmpty() }?.toInt()?.coerceAtMost(video.size - 1) ?: (video.size - 1)
                    val part = video.copyOfRange(start, end + 1)
                    return MockResponse().setResponseCode(if (range != null) 206 else 200)
                        .setHeader("Content-Type", "video/x-matroska").setHeader("Accept-Ranges", "bytes")
                        .apply { if (range != null) setHeader("Content-Range", "bytes $start-$end/${video.size}") }
                        .setBody(Buffer().write(part))
                }
            }
            start()
        }
        val proxy = StreamProxy({ bridge.url("/").toString().trimEnd('/') }, { "k" })
        val factory = MediaPlayerFactory("--vout=dummy", "--aout=dummy", "--no-video-title-show", "--quiet")
        val mp = factory.mediaPlayers().newMediaPlayer()
        try {
            mp.media().play(proxy.url("/stream/movie/603"))
            val t0 = System.currentTimeMillis()
            while (mp.status().time() < 1500 && System.currentTimeMillis() - t0 < 15_000) Thread.sleep(100)
            check(mp.status().time() >= 1500) { "VLC didn't play: time=${mp.status().time()} ranges=$ranges" }
            check(mp.status().length() in 11_000..13_000) { "length ${mp.status().length()}" }
            mp.controls().setTime(8_000)   // seek: VLC asks for a later byte range through the relay
            val t1 = System.currentTimeMillis()
            while (mp.status().time() < 8_000 && System.currentTimeMillis() - t1 < 10_000) Thread.sleep(100)
            check(mp.status().time() >= 8_000) { "seek failed: ${mp.status().time()}" }
            check(ranges.isNotEmpty()) { "no requests" }
        } finally {
            mp.controls().stop(); mp.release(); factory.release(); proxy.stop(); bridge.shutdown()
        }
    }
}
