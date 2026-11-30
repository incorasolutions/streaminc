package com.streaminc.tv

import androidx.test.core.app.ApplicationProvider
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.Prefs
import com.streaminc.tv.ui.AppState
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.After
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.security.KeyFactory
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.spec.X509EncodedKeySpec
import java.util.Base64

/**
 * Secure connection, end to end: the app pairs (sends only its public key), gets a certificate signed by the
 * bridge's CA, then talks to the TLS port that requires that certificate. A bridge with another CA is refused.
 */
@RunWith(RobolectricTestRunner::class)
class SecureTest {
    private val prefs = Prefs(ApplicationProvider.getApplicationContext<android.content.Context>())
    private val servers = mutableListOf<MockWebServer>()

    @After fun tearDown() {
        servers.forEach { runCatching { it.shutdown() } }
        prefs.forgetDevice(); prefs.secureOn = false; prefs.activeHost = null; prefs.activePort = 0
        Api.useIdentity(null) { null }
    }

    private fun bridgeCa() = HeldCertificate.Builder().certificateAuthority(0).commonName("Streaminc bridge CA test").build()

    /** The TLS gate: our server certificate, and a device certificate from [ca] is required. */
    private fun gate(ca: HeldCertificate, seen: MutableList<Int>): MockWebServer {
        val serverCert = HeldCertificate.Builder().commonName("streaminc-bridge").addSubjectAlternativeName("streaminc-bridge")
            .signedBy(ca).build()
        val hc = HandshakeCertificates.Builder().heldCertificate(serverCert, ca.certificate)
            .addTrustedCertificate(ca.certificate).build()
        return MockWebServer().apply {
            useHttps(hc.sslSocketFactory(), false)
            requireClientAuth()
            dispatcher = object : Dispatcher() {
                override fun dispatch(request: RecordedRequest): MockResponse {
                    seen += request.handshake?.peerCertificates?.size ?: 0
                    return MockResponse().setHeader("Content-Type", "application/json")
                        .setBody("""{"bridge":"0.22.0","features":{},"secure":{"port":0,"running":true}}""")
                }
            }
            start(); servers += this
        }
    }

    @Test fun pairsAndUsesTheSecurePort() {
        val ca = bridgeCa()
        val seen = mutableListOf<Int>()
        val secure = gate(ca, seen)
        val sentKeys = mutableListOf<String>()
        // The plain address: health says the secure port runs; enroll signs the device's public key.
        val plain = MockWebServer().apply {
            dispatcher = object : Dispatcher() {
                override fun dispatch(request: RecordedRequest): MockResponse {
                    val body = when (request.requestUrl!!.encodedPath) {
                        "/api/health" -> """{"bridge":"0.22.0","features":{},"secure":{"port":${secure.port},"running":true}}"""
                        "/api/devices/enroll" -> {
                            val key = Regex("\"publicKey\":\"([^\"]+)\"").find(request.body.readUtf8())!!.groupValues[1]
                            sentKeys += key
                            val pub = KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(Base64.getDecoder().decode(key)))
                            // The bridge never gets the private key: a throwaway one fills the slot in the test builder.
                            val placeholder = KeyPairGenerator.getInstance("EC").generateKeyPair().private
                            val cert = HeldCertificate.Builder().keyPair(KeyPair(pub, placeholder)).commonName("TV")
                                .signedBy(ca).build()
                            """{"cert":${q(cert.certificatePem())},"ca":${q(ca.certificatePem())},"port":${secure.port},"serial":"1"}"""
                        }
                        else -> "{}"
                    }
                    return MockResponse().setHeader("Content-Type", "application/json").setBody(body)
                }
            }
            start(); servers += this
        }
        prefs.bridgeUrl = plain.url("/").toString().trimEnd('/')
        val app = AppState(Api(prefs), prefs, androidx.navigation.NavHostController(ApplicationProvider.getApplicationContext()))
        runBlocking { app.ensureSecure(force = true) }
        check(app.secureState == "on") { "state ${app.secureState}: ${app.secureError}" }
        check(app.api.baseUrl.startsWith("https://") && app.api.baseUrl.endsWith(":${secure.port}")) { app.api.baseUrl }
        check(sentKeys.size == 1 && prefs.deviceKey.isNotBlank() && sentKeys[0] != prefs.deviceKey) { "only the public key is sent" }
        check(seen.isNotEmpty() && seen.all { it > 0 }) { "the gate saw a client certificate: $seen" }

        // An impostor on the secure port (another CA): the app refuses to talk to it.
        val impostor = gate(bridgeCa(), mutableListOf())
        prefs.securePort = impostor.port; prefs.activePort = impostor.port
        val r = runCatching { runBlocking { app.api.health() } }
        check(r.isFailure) { "talked to a bridge with another CA" }
        check(impostor.requestCount == 0)
    }

    /** Away from home: the home address doesn't answer, so the app uses the public name, still pinned. */
    @Test fun awayUsesThePublicName() {
        val ca = bridgeCa()
        val seen = mutableListOf<Int>()
        val gateAway = gate(ca, seen)
        // A device already paired at home (key made here, certificate signed by the bridge's CA).
        val (priv, pub) = com.streaminc.tv.data.Secure.newKeyPair()
        val pubKey = KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(Base64.getDecoder().decode(pub)))
        val cert = HeldCertificate.Builder().keyPair(KeyPair(pubKey, KeyPairGenerator.getInstance("EC").generateKeyPair().private))
            .commonName("TV").signedBy(ca).build()
        prefs.deviceKey = priv; prefs.deviceCert = cert.certificatePem(); prefs.bridgeCa = ca.certificatePem()
        val closed = java.net.ServerSocket(0).use { it.localPort }   // nothing listens here: "home" is out of reach
        prefs.bridgeUrl = "http://localhost:$closed"; prefs.securePort = closed
        prefs.remoteHost = "127.0.0.1"; prefs.remotePort = gateAway.port; prefs.lastRoute = "home"
        try {
            val app = AppState(Api(prefs), prefs, androidx.navigation.NavHostController(ApplicationProvider.getApplicationContext()))
            runBlocking { app.ensureSecure(force = true) }
            check(app.secureState == "on" && app.secureRoute == "away") { "${app.secureState}/${app.secureRoute}: ${app.secureError}" }
            check(app.api.baseUrl == "https://127.0.0.1:${gateAway.port}") { app.api.baseUrl }
            check(prefs.lastRoute == "away")   // tried first next time
            check(seen.isNotEmpty() && seen.all { it > 0 })
        } finally { prefs.remoteHost = ""; prefs.remotePort = 0; prefs.lastRoute = "home"; prefs.activeHost = null; prefs.activePort = 0 }
    }

    private fun q(s: String) = "\"" + s.replace("\n", "\\n") + "\""
}
