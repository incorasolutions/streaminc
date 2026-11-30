package com.streaminc.tv.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import okhttp3.Request
import java.io.File
import java.security.MessageDigest

/** One app the bridge offers (from the update zip): TV / phone APK or the Windows zip. */
@Serializable
data class AppRelease(val versionName: String = "", val versionCode: Long = 0, val size: Long = 0,
                      val sha256: String = "", val url: String = "")

@Serializable
data class AppsInfo(val tv: AppRelease? = null, val phone: AppRelease? = null, val windows: AppRelease? = null,
                    /** Streaminc-Setup.exe (installed copies update with it). */
                    val windowsSetup: AppRelease? = null,
                    /** Streaminc Tablet (com.streaminc.tablet). */
                    val tablet: AppRelease? = null,
                    /** streaminc for Linux (.deb). */
                    val linux: AppRelease? = null)

object AppUpdates {
    /** "0.27.0" > "0.26.3"? */
    fun newer(candidate: String, installed: String): Boolean {
        fun parts(v: String) = v.trim().split(".", "-").map { it.filter(Char::isDigit).toIntOrNull() ?: 0 }
        val a = parts(candidate); val b = parts(installed)
        for (i in 0 until maxOf(a.size, b.size)) {
            val x = a.getOrElse(i) { 0 }; val y = b.getOrElse(i) { 0 }
            if (x != y) return x > y
        }
        return false
    }

    /** Download an update through the bridge (secure connection, your key) and check its SHA-256. */
    suspend fun download(api: Api, rel: AppRelease, dest: File, onProgress: (Float) -> Unit = {}) = withContext(Dispatchers.IO) {
        dest.parentFile?.mkdirs()
        val req = Request.Builder().url(api.baseUrl + rel.url).header("X-Api-Key", api.apiKey).build()
        Api.http.newCall(req).execute().use { r ->
            if (!r.isSuccessful) throw ApiException("Download failed (HTTP ${r.code})", r.code)
            val body = r.body ?: throw ApiException("Empty download")
            val total = body.contentLength().takeIf { it > 0 } ?: rel.size
            val md = MessageDigest.getInstance("SHA-256")
            var done = 0L
            dest.outputStream().use { out ->
                body.byteStream().use { inp ->
                    val buf = ByteArray(256 * 1024)
                    while (true) {
                        val n = inp.read(buf)
                        if (n < 0) break
                        out.write(buf, 0, n); md.update(buf, 0, n); done += n
                        if (total > 0) onProgress((done.toFloat() / total).coerceIn(0f, 1f))
                    }
                }
            }
            val sha = md.digest().joinToString("") { "%02x".format(it) }
            if (rel.sha256.isNotBlank() && !sha.equals(rel.sha256, ignoreCase = true)) {
                dest.delete()
                throw ApiException("The download was damaged (checksum mismatch). Try again.")
            }
        }
    }
}
