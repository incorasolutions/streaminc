import QtQuick
import QtQuick.Controls

// Watch & burn: the download client is fetching it; it starts by itself as soon as enough of the beginning is there.
// Back leaves it (it's burned 48 hours after you last played it, or now with "Burn it now").
FocusScope {
    id: page
    property string kind: "movie"
    property int itemId: 0
    property string title: ""
    property string subtitle: ""
    property var st: ({})
    focus: true
    Timer {
        interval: 2000; repeat: true; running: page.StackView.status === StackView.Active; triggeredOnStart: true
        onTriggered: app.get("/api/burn/" + page.kind + "/" + page.itemId + "/status", function (s) {
            page.st = s
            if (s.playable) {
                running = false
                app.back()
                app.play({ kind: page.kind, id: page.itemId, title: [page.title, page.subtitle].filter(function (x) { return x }).join(" · "), burn: true }, 0)
            }
        }, function () {})
    }
    Column {
        anchors.centerIn: parent; spacing: 22; width: 1300
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "🔥 Watch & burn"; color: Theme.gold; font.pixelSize: 34 }
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: [page.title, page.subtitle].filter(function (x) { return x }).join(" · ")
               color: Theme.textHi; font.pixelSize: 48; font.weight: Font.Bold; width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter; color: Theme.textBody; font.pixelSize: 30
            text: page.st.state === "downloading" || page.st.state === "ready"
                  ? "Getting the beginning… " + Theme.pct(page.st.buffered || 0) + "   ·   downloaded " + Theme.pct(page.st.progress || 0)
                  : (page.st.message || "Getting it…")
        }
        Text {     // like Torrenter's buffering: speed, seeds and peers (and the ⚡ Fastest race)
            anchors.horizontalCenter: parent.horizontalCenter; color: Theme.muted; font.pixelSize: 26
            visible: text !== ""
            text: {
                var s = page.st, out = []
                if (s.racing > 1) out.push("⚡ trying " + s.racing + " releases, keeping the fastest")
                if (s.speed !== undefined) out.push("↓ " + (s.speed >= 1048576 ? (s.speed / 1048576).toFixed(1) + " MB/s" : Math.round((s.speed || 0) / 1024) + " KB/s"))
                if (s.seeds !== undefined) out.push(s.seeds + " seeds · " + (s.peers || 0) + " peers")
                return out.join("   ·   ")
            }
        }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter; width: 800; height: 10; radius: 5; color: Theme.navy700
            Rectangle { height: parent.height; radius: 5; color: Theme.gold; width: parent.width * Math.min(1, page.st.buffered || 0) }
        }
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "It starts by itself.  Back: leave it for later (it's kept 48 hours)."; color: Theme.muted; font.pixelSize: 24 }
    }
}
