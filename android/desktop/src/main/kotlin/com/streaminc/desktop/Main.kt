package com.streaminc.desktop

import androidx.compose.runtime.LaunchedEffect
import coil3.toUri
import androidx.compose.runtime.remember
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.type
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Window
import androidx.compose.ui.window.WindowPlacement
import androidx.compose.ui.window.application
import androidx.compose.ui.window.rememberWindowState
import coil3.ImageLoader
import coil3.compose.setSingletonImageLoaderFactory
import coil3.network.okhttp.OkHttpNetworkFetcherFactory
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.Prefs

fun main() = application {
    val prefs = remember { Prefs(DesktopStore()) }
    val app = remember { DesktopState(Api(prefs), prefs) }
    val state = rememberWindowState(width = 1360.dp, height = 860.dp)
    // Pictures load through the same connection as everything else (secure port + device certificate).
    setSingletonImageLoaderFactory { ctx -> streamincImageLoader(ctx) }
    LaunchedEffect(app.fullScreen) {
        state.placement = if (app.fullScreen) WindowPlacement.Fullscreen else WindowPlacement.Floating
    }
    Window(
        onCloseRequest = { runCatching { app.music.release() }; app.proxy.stop(); exitApplication() },
        state = state,
        title = "streaminc",
        onPreviewKeyEvent = { e ->
            when {
                e.type != KeyEventType.KeyDown -> false
                e.key == Key.Escape && app.fullScreen -> { app.fullScreen = false; true }
                e.key == Key.Escape && app.route != Route.Main && app.route != Route.Setup -> { app.back(); true }
                e.key == Key.F && app.route is Route.Player -> { app.fullScreen = !app.fullScreen; true }
                else -> false
            }
        },
    ) {
        StreamincDesktop(app)
    }
}

/** Pictures load through the same connection as everything else: per request, the connection in use *now* (after
 *  pairing it carries this PC's certificate for the secure port). */
fun streamincImageLoader(ctx: coil3.PlatformContext): ImageLoader = ImageLoader.Builder(ctx).components {
    add(OkHttpNetworkFetcherFactory(callFactory = { okhttp3.Call.Factory { request -> Api.http.newCall(request) } }))
    // pictures the bridge keeps ("/img/…", like Emby): loaded from the bridge with this PC's key
    add(coil3.map.Mapper<String, coil3.Uri> { data, _ ->
        com.streaminc.tv.data.Api.bridgePicture(data)?.toUri()
    })
}.build()
