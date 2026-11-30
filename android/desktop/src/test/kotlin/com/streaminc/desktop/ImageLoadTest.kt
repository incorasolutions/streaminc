package com.streaminc.desktop

import coil3.ImageLoader
import coil3.PlatformContext
import coil3.network.okhttp.OkHttpNetworkFetcherFactory
import coil3.request.ErrorResult
import coil3.request.ImageRequest
import coil3.request.SuccessResult
import com.streaminc.tv.data.Api
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okio.Buffer
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.awt.image.BufferedImage

class ImageLoadTest {
    private fun png(): ByteArray {
        val img = BufferedImage(40, 60, BufferedImage.TYPE_INT_RGB).apply { for (x in 0 until 40) for (y in 0 until 60) setRGB(x, y, 0xCC3344) }
        return ByteArrayOutputStream().also { javax.imageio.ImageIO.write(img, "png", it) }.toByteArray()
    }

    /** Posters load through the app's picture loader (the same one Main.kt sets up). */
    @Test fun posterLoads() {
        val server = MockWebServer().apply {
            enqueue(MockResponse().setHeader("Content-Type", "image/png").setBody(Buffer().write(png())))
            start()
        }
        try {
            val loader = streamincImageLoader(PlatformContext.INSTANCE)
            val r = runBlocking { loader.execute(ImageRequest.Builder(PlatformContext.INSTANCE).data(server.url("/api/poster/1?api_key=k").toString()).build()) }
            check(r is SuccessResult) { "failed: ${(r as? ErrorResult)?.throwable}" }
        } finally { server.shutdown() }
    }
}
