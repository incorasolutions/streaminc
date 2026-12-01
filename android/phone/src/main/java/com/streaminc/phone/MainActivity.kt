package com.streaminc.phone

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.streaminc.tv.data.Api

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        // Pictures load through the same connection as everything else (secure port + device certificate).
        coil.Coil.setImageLoader(coil.ImageLoader.Builder(this)
            .callFactory { okhttp3.Call.Factory { request -> Api.http.newCall(request) } }
            // pictures the bridge keeps ("/img/…", like Emby): loaded from the bridge with this device's key
            .components { add(coil.map.Mapper<String, okhttp3.HttpUrl> { data, _ ->
                Api.bridgePicture(data)?.let { okhttp3.HttpUrl.Companion.run { it.toHttpUrlOrNull() } }
            }) }
            .build())
        setContent { StreamincPhone() }
    }
}
