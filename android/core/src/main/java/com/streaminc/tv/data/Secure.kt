package com.streaminc.tv.data

import java.io.ByteArrayInputStream
import java.net.Socket
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.PrivateKey
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.security.spec.ECGenParameterSpec
import java.security.spec.PKCS8EncodedKeySpec
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLEngine
import javax.net.ssl.SSLSocket
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509ExtendedTrustManager
import javax.net.ssl.X509TrustManager

/**
 * Secure connection to the bridge (v0.22): this device has its own key (made here, never sent anywhere) and a
 * certificate the bridge signed for it. The bridge's certificate authority is pinned: for the bridge's address
 * only certificates from that authority are accepted. Other sites (e.g. TMDB pictures) are checked as usual.
 */
object Secure {
    /** This device's key and certificate, and the bridge's CA, as stored in [Prefs]. */
    class Identity(val key: PrivateKey, val cert: X509Certificate, val ca: X509Certificate, val port: Int) {
        val caFingerprint: String get() = fingerprint(ca)
    }

    private val certs = CertificateFactory.getInstance("X.509")

    /** Android before 7.0 has no per-address trust hook (the apps set this; Windows always has it). */
    @Volatile var extendedTrust: Boolean = true

    private fun b64(bytes: ByteArray): String = okio.ByteString.of(*bytes).base64()
    private fun unb64(s: String): ByteArray = okio.ByteString.Companion.run { s.decodeBase64() }?.toByteArray()
        ?: throw IllegalArgumentException("bad base64")

    fun parseCert(pem: String): X509Certificate = certs.generateCertificate(ByteArrayInputStream(pem.toByteArray())) as X509Certificate

    /** A new key pair for this device: returns (private key as PKCS#8 base64, public key as base64 for the bridge). */
    fun newKeyPair(): Pair<String, String> {
        val g = KeyPairGenerator.getInstance("EC").apply { initialize(ECGenParameterSpec("secp256r1")) }
        val kp = g.generateKeyPair()
        return b64(kp.private.encoded) to b64(kp.public.encoded)
    }

    fun load(prefs: Prefs): Identity? = runCatching {
        val key = prefs.deviceKey.ifBlank { return null }
        val cert = prefs.deviceCert.ifBlank { return null }
        val ca = prefs.bridgeCa.ifBlank { return null }
        Identity(
            KeyFactory.getInstance("EC").generatePrivate(PKCS8EncodedKeySpec(unb64(key))),
            parseCert(cert), parseCert(ca), prefs.securePort,
        )
    }.getOrNull()

    fun fingerprint(c: X509Certificate): String =
        java.security.MessageDigest.getInstance("SHA-256").digest(c.encoded).joinToString(":") { "%02X".format(it) }

    /** First 8 bytes, to compare with the bridge setup page. */
    fun short(fp: String) = fp.split(":").take(8).joinToString(":")

    /** TLS for OkHttp: our client certificate, and the bridge's CA pinned for [bridgeHost]. */
    fun tls(id: Identity, bridgeHost: () -> String?): Triple<javax.net.ssl.SSLSocketFactory, X509TrustManager, HostnameVerifier> {
        val ks = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null)
            setKeyEntry("device", id.key, CharArray(0), arrayOf(id.cert, id.ca))
        }
        val kmf = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply { init(ks, CharArray(0)) }
        val trust: X509TrustManager =
            if (extendedTrust) BridgeTrust(id.ca, bridgeHost) else SimpleTrust(id.ca)
        val ctx = SSLContext.getInstance("TLS").apply { init(kmf.keyManagers, arrayOf(trust), null) }
        // Other sites (e.g. image.tmdb.org posters): the normal name check. Not HttpsURLConnection's default: on
        // Windows / Linux (desktop Java) that one always says no, so every poster failed once the PC was paired.
        val system: HostnameVerifier = okhttp3.internal.tls.OkHostnameVerifier
        val verifier = HostnameVerifier { host, session ->
            if (host == bridgeHost()) {
                // The chain was already checked against the pinned CA (see BridgeTrust): the name is informational.
                (session.peerCertificates.firstOrNull() as? X509Certificate)?.issuerX500Principal == id.ca.subjectX500Principal
            } else system.verify(host, session)
        }
        return Triple(ctx.socketFactory, trust, verifier)
    }

    private fun trustManagerFor(ks: KeyStore?): X509TrustManager =
        TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(ks) }
            .trustManagers.filterIsInstance<X509TrustManager>().first()

    /** Android 6: no per-address hook; our CA or the system's. The address check ([tls]'s verifier) still
     *  requires the bridge's certificate to come from our CA. */
    private class SimpleTrust(ca: X509Certificate) : X509TrustManager {
        private val ours = trustManagerFor(KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null); setCertificateEntry("streaminc-ca", ca)
        })
        private val system = trustManagerFor(null)
        override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) =
            try { ours.checkServerTrusted(chain, authType) } catch (_: Exception) { system.checkServerTrusted(chain, authType) }
        override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) = system.checkClientTrusted(chain, authType)
        override fun getAcceptedIssuers(): Array<X509Certificate> = system.acceptedIssuers
    }

    /** Bridge address: only our CA. Anything else: the system's usual checks. */
    private class BridgeTrust(ca: X509Certificate, private val bridgeHost: () -> String?) : X509ExtendedTrustManager() {
        private val ours = trustManagerFor(KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null); setCertificateEntry("streaminc-ca", ca)
        })
        private val system = trustManagerFor(null)

        private fun check(chain: Array<X509Certificate>, authType: String, host: String?) {
            if (host != null && host == bridgeHost()) ours.checkServerTrusted(chain, authType)
            else system.checkServerTrusted(chain, authType)
        }

        override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String, socket: Socket?) =
            check(chain, authType, (socket as? SSLSocket)?.handshakeSession?.peerHost ?: socket?.inetAddress?.hostAddress)
        override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String, engine: SSLEngine?) =
            check(chain, authType, engine?.peerHost)
        override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) =
            try { ours.checkServerTrusted(chain, authType) } catch (_: Exception) { system.checkServerTrusted(chain, authType) }
        override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String, socket: Socket?) = system.checkClientTrusted(chain, authType)
        override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String, engine: SSLEngine?) = system.checkClientTrusted(chain, authType)
        override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) = system.checkClientTrusted(chain, authType)
        override fun getAcceptedIssuers(): Array<X509Certificate> = system.acceptedIssuers
    }
}
