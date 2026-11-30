package com.streaminc.tv.data

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.core.content.FileProvider
import java.io.File

/**
 * App updates on Android (TV and phone): the bridge offers the newest APK; it is downloaded through the secure
 * connection, its SHA-256 checked, then Android's own installer opens (you confirm; your settings are kept).
 */
object AndroidUpdate {
    @Suppress("DEPRECATION")
    fun installedCode(ctx: Context): Long = runCatching {
        val info = ctx.packageManager.getPackageInfo(ctx.packageName, 0)
        if (Build.VERSION.SDK_INT >= 28) info.longVersionCode else info.versionCode.toLong()
    }.getOrDefault(0L)

    /** The newer release for this app ("tv", "phone" or "tablet"), or null. */
    suspend fun check(api: Api, ctx: Context, platform: String): AppRelease? = runCatching {
        val all = api.apps()
        val rel = when (platform) { "tv" -> all.tv; "tablet" -> all.tablet; else -> all.phone }
        rel?.takeIf { it.versionCode > installedCode(ctx) }
    }.getOrNull()

    /** Download and open the installer. Returns a message for the screen when something needs you. */
    suspend fun install(api: Api, ctx: Context, rel: AppRelease, onProgress: (Float) -> Unit): String? {
        if (Build.VERSION.SDK_INT >= 26 && !ctx.packageManager.canRequestPackageInstalls()) {
            ctx.startActivity(Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + ctx.packageName)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            return "Allow Streaminc to install updates (the switch that just opened), then press Update again."
        }
        val file = File(ctx.cacheDir, "updates/streaminc-update.apk")
        AppUpdates.download(api, rel, file, onProgress)
        val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".updates", file)
        ctx.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
        return null
    }
}
