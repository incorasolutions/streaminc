package com.streaminc.desktop

import com.streaminc.tv.data.Api
import com.streaminc.tv.data.AppUpdates
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.Prefs
import com.streaminc.tv.data.SubtitleOption
import com.streaminc.tv.data.SubtitleOrder
import com.streaminc.tv.data.WatchDoc
import com.streaminc.tv.data.WatchSync
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

class SyncAndUpdateTest {
    @get:Rule val tmp = TemporaryFolder()

    /** A tiny bridge that merges watch state like the real one (newest change wins). */
    private fun bridge(): MockWebServer {
        var state = WatchDoc()
        return MockWebServer().apply {
            dispatcher = object : Dispatcher() {
                override fun dispatch(request: RecordedRequest): MockResponse {
                    if (request.method == "PUT") synchronized(this) {
                        val d = Api.json.decodeFromString(WatchDoc.serializer(), request.body.readUtf8())
                        state = WatchDoc(
                            state.marks + d.marks.filter { (k, v) -> v.at > (state.marks[k]?.at ?: 0) },
                            state.progress + d.progress.filter { (k, v) -> v.at > (state.progress[k]?.at ?: 0) })
                    }
                    return MockResponse().setHeader("Content-Type", "application/json")
                        .setBody(Api.json.encodeToString(WatchDoc.serializer(), state))
                }
            }
            start()
        }
    }

    private fun device(name: String, url: String): Pair<Prefs, WatchSync> {
        val p = Prefs(DesktopStore(File(tmp.root, "$name.properties")))
        p.bridgeUrl = url
        return p to WatchSync(Api(p), p).also { it.install() }
    }

    /** Watched on the TV → shows on the phone; progress too; un-watching later wins over the older mark. */
    @Test fun watchedFollowsYouBetweenDevices() = runBlocking {
        val b = bridge()
        try {
            val url = b.url("/").toString().trimEnd('/')
            val (tv, tvSync) = device("tv", url)
            val (phone, phoneSync) = device("phone", url)
            tv.setWatched("movie:603", true)
            tv.saveProgress(PlayTarget("episode", 7, "S01E01"), 600_000, 2_400_000)
            tvSync.flush()
            phoneSync.pull()
            check(phone.isWatched("movie:603")) { "watched didn't arrive" }
            check(phone.progressList().single().positionMs == 600_000L)
            Thread.sleep(5)
            phone.setWatched("movie:603", false)
            phoneSync.flush()
            tvSync.pull()
            check(!tv.isWatched("movie:603")) { "newer change should win" }
        } finally { b.shutdown() }
    }

    @Test fun subtitlesGroupedRomanianFirstThenEnglish() {
        fun s(id: String, lang: String, name: String) = SubtitleOption(id, "P", lang, name)
        val list = listOf(s("1", "fr", "French"), s("2", "en", "English"), s("3", "ro", "Romanian"),
            s("4", "de", "German"), s("5", "en", "English"), s("6", "ro", "Romanian"), s("7", "ar", "Arabic"))
        val g = SubtitleOrder.grouped(list, listOf("ro", "en"))
        check(g.map { it.first } == listOf("Romanian", "English", "Arabic", "French", "German")) { g.map { it.first } }
        check(g[0].second.map { it.id } == listOf("3", "6"))   // the bridge's best-match order stays inside a language
    }

    @Test fun versionsCompare() {
        check(AppUpdates.newer("0.27.0", "0.26.3") && !AppUpdates.newer("0.26.0", "0.26.0") && AppUpdates.newer("0.27.10", "0.27.9"))
    }

    @Test fun updaterRefusesZipEntriesOutsideItsFolder() {
        val z = File(tmp.root, "evil.zip")
        ZipOutputStream(z.outputStream()).use { it.putNextEntry(ZipEntry("../../escape.txt")); it.write(1); it.closeEntry() }
        val r = runCatching { DesktopUpdate.unzip(z, File(tmp.root, "out")) }
        check(r.isFailure && !File(tmp.root.parentFile.parentFile, "escape.txt").exists())
    }

    /** Started from the installed app (Streaminc.exe, app\\Streaminc.jar, runtime\\): updates with the installer. */
    @Test fun recognisesTheInstalledApp() {
        val dir = File(tmp.root, "Programs/Streaminc").apply { mkdirs() }
        val jar = File(dir, "app/Streaminc.jar").apply { parentFile.mkdirs(); writeText("x") }
        check(DesktopUpdate.installedFolder(jar) == null)            // no Streaminc.exe / runtime yet
        File(dir, "Streaminc.exe").writeText("x"); File(dir, "runtime").mkdirs()
        check(DesktopUpdate.installedFolder(jar) == dir)
        val portable = File(tmp.root, "Streaminc/Streaminc.jar").apply { parentFile.mkdirs(); writeText("x") }
        check(DesktopUpdate.installedFolder(portable) == null)
    }
}
