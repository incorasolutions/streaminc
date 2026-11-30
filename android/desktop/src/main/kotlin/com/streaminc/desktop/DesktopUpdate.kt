package com.streaminc.desktop

import com.streaminc.tv.data.Api
import com.streaminc.tv.data.AppRelease
import com.streaminc.tv.data.AppUpdates
import java.io.File
import java.util.zip.ZipInputStream
import kotlin.system.exitProcess

/**
 * App updates on Windows, downloaded from the bridge through the secure connection and checked (SHA-256):
 *  - installed with Streaminc-Setup.exe: the new setup runs quietly (/S /UPDATE), waits for Streaminc to close,
 *    installs over it and starts it again;
 *  - the unzipped portable app (Streaminc.bat next to Streaminc.jar): the new zip is copied over it by a small helper.
 * Settings and pairing stay either way (%APPDATA%\Streaminc).
 */
object DesktopUpdate {
    suspend fun check(api: Api): AppRelease? = runCatching {
        val apps = api.apps()
        val rel = when {
            isLinux -> apps.linux
            installedFolder() != null -> apps.windowsSetup ?: apps.windows
            else -> apps.windows ?: apps.windowsSetup
        }
        rel?.takeIf { AppUpdates.newer(it.versionName, APP_VERSION) }
    }.getOrNull()

    /** The install folder (Streaminc.exe, app\Streaminc.jar, runtime\) when started from the installed app, else null. */
    fun installedFolder(jar: File? = runningJar()): File? = jar?.parentFile?.takeIf { it.name.equals("app", ignoreCase = true) }
        ?.parentFile?.takeIf { File(it, "Streaminc.exe").isFile && File(it, "runtime").isDirectory }

    private fun runningJar(): File? = runCatching {
        File(DesktopState::class.java.protectionDomain.codeSource.location.toURI())
    }.getOrNull()?.takeIf { it.isFile }

    /** The folder of the unzipped app, or null (e.g. installed from the MSI). */
    fun appFolder(): File? = runCatching {
        File(DesktopState::class.java.protectionDomain.codeSource.location.toURI()).parentFile
    }.getOrNull()?.takeIf { File(it, "Streaminc.bat").isFile && File(it, "Streaminc.jar").isFile }

    /** Returns a message when it can't finish by itself; otherwise Streaminc restarts in the new version. */
    suspend fun install(api: Api, rel: AppRelease, onProgress: (Float) -> Unit): String? {
        val work = File(System.getProperty("java.io.tmpdir"), "streaminc-update").apply { deleteRecursively(); mkdirs() }
        if (rel.url.endsWith(".deb", ignoreCase = true)) {
            // Linux: the new package opens in the system's installer (Software Install asks for your password).
            val deb = File(File(System.getProperty("user.home"), "Downloads").apply { mkdirs() }, "streaminc-${rel.versionName}.deb")
            AppUpdates.download(api, rel, deb, onProgress)
            runCatching { ProcessBuilder("xdg-open", deb.path).start() }
            return "Saved ${deb.path} and opened it: click Install (it asks for your password), then start streaminc again."
        }
        if (rel.url.endsWith(".exe", ignoreCase = true)) {
            val setup = File(work, "Streaminc-Setup.exe")
            AppUpdates.download(api, rel, setup, onProgress)
            if (installedFolder() != null) {
                // Quiet update: the setup waits until Streaminc has closed, installs and starts it again.
                ProcessBuilder(setup.path, "/S", "/UPDATE").start()
                exitProcess(0)
            }
            // Not installed yet (e.g. the portable app): open the installer normally.
            ProcessBuilder(setup.path).start()
            return "The Streaminc installer has opened: follow it, then start Streaminc from the Start menu."
        }
        val zip = File(work, "Streaminc-windows.zip")
        AppUpdates.download(api, rel, zip, onProgress)
        val dir = appFolder()
        if (dir == null) {
            val dl = File(File(System.getProperty("user.home"), "Downloads").apply { mkdirs() }, "Streaminc-windows-${rel.versionName}.zip")
            zip.copyTo(dl, overwrite = true)
            runCatching { java.awt.Desktop.getDesktop().open(dl.parentFile) }
            return "Saved to ${dl.path}. Unzip it over your Streaminc folder (or build a new installer)."
        }
        val fresh = File(work, "new")
        unzip(zip, fresh)
        val src = File(fresh, "Streaminc").takeIf { it.isDirectory } ?: fresh
        val pid = ProcessHandle.current().pid()
        val bat = File(work, "update.bat")
        bat.writeText("""
            @echo off
            :wait
            tasklist /FI "PID eq $pid" 2>nul | find "$pid" >nul && (timeout /t 1 /nobreak >nul & goto wait)
            xcopy /E /Y /Q "${src.path}\*" "${dir.path}\" >nul
            start "" "${dir.path}\Streaminc.bat"
        """.trimIndent().replace("\n", "\r\n"))
        ProcessBuilder("cmd", "/c", "start", "\"Streaminc update\"", "/min", bat.path).start()
        exitProcess(0)
    }

    fun unzip(zip: File, dest: File) {
        val root = dest.canonicalFile
        ZipInputStream(zip.inputStream()).use { z ->
            while (true) {
                val e = z.nextEntry ?: break
                val f = File(root, e.name).canonicalFile
                require(f.path.startsWith(root.path)) { "Bad entry ${e.name}" }   // nothing outside the folder
                if (e.isDirectory) f.mkdirs() else { f.parentFile.mkdirs(); f.outputStream().use { z.copyTo(it) } }
            }
        }
    }
}
