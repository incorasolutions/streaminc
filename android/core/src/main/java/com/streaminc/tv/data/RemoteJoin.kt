package com.streaminc.tv.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.security.SecureRandom
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/**
 * Joining from outside the home with an invite code: the address is the bridge's secure port
 * (e.g. https://myhome.example.com:8788). The bridge lets a device without a certificate do exactly two things there:
 * redeem the code, and pair itself with the key that code gave it. Then this device is paired like any other.
 *
 * The bridge's certificate comes from its own certificate authority, which this device only learns while pairing;
 * so the certificate the bridge showed is checked against the authority it handed over (and pinned from then on).
 */
object RemoteJoin {
    /** "https://host:8788" / "host:8788" / "https://host" (port 8788) → host and port; null for a plain home address. */
    fun parse(address: String): Pair<String, Int>? {
        val a = address.trim().trimEnd('/')
        if (a.isBlank()) return null
        val https = a.startsWith("https://", ignoreCase = true)
        val uri = runCatching { java.net.URI(if ("://" in a) a else "http://$a") }.getOrNull() ?: return null
        val host = uri.host ?: return null
        val port = when {
            uri.port > 0 -> uri.port
            https -> 8788
            else -> return null
        }
        return if (https || port == 8788) host to port else null
    }

    /** Redeem [code] and pair this device; saves the key, the certificate and the bridge's addresses in [prefs]. */
    suspend fun join(prefs: Prefs, host: String, port: Int, code: String, deviceName: String): JoinResult = withContext(Dispatchers.IO) {
        var shown: X509Certificate? = null
        val firstContact = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) {}
            override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) { shown = chain.firstOrNull() }
            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
        }
        val tls = SSLContext.getInstance("TLS").apply { init(null, arrayOf(firstContact), SecureRandom()) }
        val http = OkHttpClient.Builder()
            .sslSocketFactory(tls.socketFactory, firstContact)
            .hostnameVerifier { _, _ -> true }   // checked below: the certificate must come from the bridge's own CA
            .connectTimeout(15, TimeUnit.SECONDS).readTimeout(30, TimeUnit.SECONDS)
            .build()
        val base = "https://$host:$port"
        fun post(path: String, body: String, key: String? = null): String {
            val req = Request.Builder().url(base + path).post(body.toRequestBody("application/json".toMediaType()))
                .apply { if (key != null) header("X-Api-Key", key) }.build()
            http.newCall(req).execute().use { r ->
                val text = r.body?.string().orEmpty()
                if (!r.isSuccessful) throw ApiException(errorDetail(text) ?: "HTTP ${r.code}", r.code)
                return text
            }
        }
        val joined = Api.json.decodeFromString(JoinResult.serializer(),
            post("/api/join", Api.json.encodeToString(JoinBody.serializer(), JoinBody(code.trim(), device = deviceName))))
        val (priv, pub) = Secure.newKeyPair()
        val enrolled = Api.json.decodeFromString(Enrolled.serializer(),
            post("/api/devices/enroll", Api.json.encodeToString(EnrollBody.serializer(), EnrollBody(pub, deviceName)), joined.key))
        val ca = Secure.parseCert(enrolled.ca)
        val server = shown ?: throw ApiException("The bridge didn't show its certificate.")
        try {
            server.verify(ca.publicKey)
        } catch (e: Exception) {
            throw ApiException("That address isn't your bridge (its certificate doesn't match). Check the address.")
        }
        prefs.bridgeUrl = "http://$host:8787"
        prefs.apiKey = joined.key
        prefs.deviceKey = priv
        prefs.deviceCert = enrolled.cert
        prefs.bridgeCa = enrolled.ca
        prefs.securePort = port
        prefs.remoteHost = host
        prefs.remotePort = port
        prefs.lastRoute = "away"
        joined
    }
}
