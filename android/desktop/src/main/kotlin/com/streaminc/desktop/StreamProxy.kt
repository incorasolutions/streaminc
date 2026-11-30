package com.streaminc.desktop

import com.sun.net.httpserver.HttpExchange
import com.sun.net.httpserver.HttpServer
import com.streaminc.tv.data.Api
import okhttp3.Request
import java.net.InetAddress
import java.net.InetSocketAddress
import java.security.SecureRandom
import java.util.concurrent.Executors

/**
 * VLC can't show this PC's device certificate or the bridge key, so it plays from this small relay instead:
 * http://127.0.0.1:<port>/<secret>/stream/movie/603. Only this PC can reach it (loopback) and only with the
 * secret in the address; the relay fetches from the bridge over the secure connection (seeking works: Range).
 */
class StreamProxy(private val baseUrl: () -> String, private val apiKey: () -> String) {
    private val token = ByteArray(16).also { SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }
    private val server: HttpServer = HttpServer.create(InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 16).apply {
        executor = Executors.newCachedThreadPool { r -> Thread(r, "streaminc-relay").apply { isDaemon = true } }
        createContext("/") { ex -> runCatching { handle(ex) }.onFailure { runCatching { ex.close() } } }
        start()
    }
    val port: Int get() = server.address.port

    /** Address VLC opens for a bridge path like "/stream/movie/603". */
    fun url(path: String) = "http://127.0.0.1:$port/$token$path"

    fun stop() = server.stop(0)

    private fun handle(ex: HttpExchange) {
        val raw = ex.requestURI.rawPath
        val prefix = "/$token"
        if (!raw.startsWith("$prefix/") || ex.requestMethod !in setOf("GET", "HEAD")) {
            ex.sendResponseHeaders(404, -1); ex.close(); return
        }
        val target = baseUrl() + raw.removePrefix(prefix) + (ex.requestURI.rawQuery?.let { "?$it" } ?: "")
        val req = Request.Builder().url(target).header("X-Api-Key", apiKey()).apply {
            ex.requestHeaders.getFirst("Range")?.let { header("Range", it) }
            if (ex.requestMethod == "HEAD") head()
        }.build()
        Api.http.newCall(req).execute().use { r ->
            for (h in listOf("Content-Type", "Content-Range", "Accept-Ranges", "Content-Disposition")) {
                r.header(h)?.let { ex.responseHeaders.set(h, it) }
            }
            val len = r.header("Content-Length")?.toLongOrNull()
            if (ex.requestMethod == "HEAD") {
                len?.let { ex.responseHeaders.set("Content-Length", it.toString()) }
                ex.sendResponseHeaders(r.code, -1)
            } else {
                ex.sendResponseHeaders(r.code, if (len != null && len > 0) len else 0)
                ex.responseBody.use { out -> r.body?.byteStream()?.use { it.copyTo(out, 64 * 1024) } }
            }
        }
        ex.close()
    }
}
