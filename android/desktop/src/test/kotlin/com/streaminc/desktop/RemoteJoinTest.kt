package com.streaminc.desktop

import com.streaminc.tv.data.Api
import com.streaminc.tv.data.Pairing
import com.streaminc.tv.data.Prefs
import com.streaminc.tv.data.RemoteJoin
import kotlinx.coroutines.runBlocking
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class RemoteJoinTest {
    @get:Rule val tmp = TemporaryFolder()

    @Test fun addresses() {
        check(RemoteJoin.parse("https://myhome.example.com:8788") == ("myhome.example.com" to 8788))
        check(RemoteJoin.parse("myhome.example.com:8788") == ("myhome.example.com" to 8788))
        check(RemoteJoin.parse("http://myhome.example.com:8788") == ("myhome.example.com" to 8788))   // the mistake from the screenshot
        check(RemoteJoin.parse("https://myhome.example.com") == ("myhome.example.com" to 8788))
        check(RemoteJoin.parse("http://192.168.7.101:8787") == null)
        check(RemoteJoin.parse("192.168.7.101") == null)
    }

    /** Against a real bridge (only when STREAMINC_JOIN_TEST=host:port:code): join from outside, then connect securely. */
    @Test fun joinsARealBridge() {
        val spec = System.getenv("STREAMINC_JOIN_TEST") ?: return
        val (host, port, code) = spec.split(":")
        val prefs = Prefs(DesktopStore(File(tmp.root, "join.properties")))
        val api = Api(prefs)
        runBlocking {
            val j = RemoteJoin.join(prefs, host, port.toInt(), code, "Zorin PC")
            check(j.key.isNotBlank() && prefs.deviceCert.isNotBlank())
            val r = Pairing.connect(api, prefs, "Zorin PC")
            check(r.state == "on") { "secure: $r" }
            api.health()   // through the secure port, with this PC's certificate
            // the code was single-use: a second device can't join with it
            val again = runCatching { RemoteJoin.join(Prefs(DesktopStore(File(tmp.root, "b.properties"))), host, port.toInt(), code, "Other") }
            check(again.isFailure) { "code worked twice" }
        }
        File(System.getenv("STREAMINC_JOIN_OUT") ?: "/dev/null").writeText("joined OK, secure=on, key=${prefs.apiKey.take(6)}…")
    }
}
