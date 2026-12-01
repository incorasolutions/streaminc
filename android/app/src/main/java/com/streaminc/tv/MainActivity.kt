package com.streaminc.tv

import android.annotation.SuppressLint
import android.os.Bundle
import android.view.KeyEvent
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.streaminc.tv.ui.StreamincApp

/** Lets the player see remote keys (play/pause/stop, D-pad) before anything else does. */
object KeyBus {
    @Volatile var handler: ((KeyEvent) -> Boolean)? = null
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Pictures load through the same connection as everything else (secure port + device certificate).
        coil.Coil.setImageLoader(coil.ImageLoader.Builder(this)
            .callFactory { okhttp3.Call.Factory { request -> com.streaminc.tv.data.Api.http.newCall(request) } }
            // pictures the bridge keeps ("/img/…", like Emby): loaded from the bridge with this device's key
            .components { add(coil.map.Mapper<String, okhttp3.HttpUrl> { data, _ ->
                com.streaminc.tv.data.Api.bridgePicture(data)?.let { okhttp3.HttpUrl.Companion.run { it.toHttpUrlOrNull() } }
            }) }
            .build())
        setContent { StreamincApp() }
    }

    @SuppressLint("RestrictedApi") // Activity.dispatchKeyEvent is public API; lint misattributes it
    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (KeyBus.handler?.invoke(event) == true) return true
        return super.dispatchKeyEvent(event)
    }
}
