package com.streaminc.tablet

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
            .build())
        setContent { StreamincPhone() }
    }
}
