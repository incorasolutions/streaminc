package com.streaminc.desktop

import com.streaminc.tv.data.Secure
import org.junit.Test
import java.security.KeyFactory
import java.security.cert.Certificate
import java.security.cert.X509Certificate
import java.security.spec.PKCS8EncodedKeySpec
import java.util.Base64
import javax.net.ssl.SSLSession

/** Regression: once paired, posters from other sites (image.tmdb.org) failed on Windows / Linux, because desktop
 *  Java's default name check says no to everything. The paired connection must check other sites' names normally. */
class HostnameTest {
    private fun res(name: String) = javaClass.classLoader.getResource(name)!!.readText()

    private fun session(cert: X509Certificate) = object : SSLSession {
        override fun getPeerCertificates(): Array<Certificate> = arrayOf(cert)
        override fun getId() = ByteArray(0); override fun getSessionContext() = null; override fun getCreationTime() = 0L
        override fun getLastAccessedTime() = 0L; override fun invalidate() {}; override fun isValid() = true
        override fun putValue(name: String?, value: Any?) {}; override fun getValue(name: String?) = null
        override fun removeValue(name: String?) {}; override fun getValueNames() = arrayOf<String>()
        override fun getLocalCertificates() = null
        @Deprecated("old API") override fun getPeerCertificateChain() = throw UnsupportedOperationException()
        override fun getPeerPrincipal() = cert.subjectX500Principal; override fun getLocalPrincipal() = null
        override fun getCipherSuite() = ""; override fun getProtocol() = "TLSv1.3"; override fun getPeerHost() = ""
        override fun getPeerPort() = 443; override fun getPacketBufferSize() = 0; override fun getApplicationBufferSize() = 0
    }

    @Test fun otherSitesNamesAreChecked() {
        val cert = Secure.parseCert(res("test-site.pem"))
        val der = Base64.getMimeDecoder().decode(res("test-site.key").lines().filter { !it.startsWith("-----") }.joinToString(""))
        val key = KeyFactory.getInstance("EC").generatePrivate(PKCS8EncodedKeySpec(der))
        val id = Secure.Identity(key, cert, Secure.parseCert(res("test-ca.pem")), 8788)
        val (_, _, verifier) = Secure.tls(id) { "bridge.home" }
        check(verifier.verify("posters.example", session(cert))) { "a matching site name must be accepted" }
        check(!verifier.verify("other.example", session(cert))) { "a wrong site name must be refused" }
    }
}
