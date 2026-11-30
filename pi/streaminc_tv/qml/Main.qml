import QtQuick
import QtQuick.Window
import QtQuick.Controls
import Streaminc

// streaminc on the TV box: everything is drawn for 1920×1080 and scaled to the screen.
Window {
    id: win
    visible: true
    color: Theme.navy950
    title: "streaminc"
    width: 1920; height: 1080

    Item {
        id: app
        objectName: "app"
        width: 1920; height: 1080
        anchors.centerIn: parent
        scale: Math.min(win.width / 1920, win.height / 1080)
        focus: true

        property var health: ({})
        property var features: health.features || ({})
        property bool canDownload: features.requests === true && !(api && api.profileKids)
        property var watchDoc: ({ marks: {}, progress: {} })

        // ------------------------------------------------------------ bridge calls (always in the background)
        function handle(reply, ok, err) {
            reply.finished.connect(function (success, payload) {
                if (success) { if (ok) ok(payload ? JSON.parse(payload) : null) }
                else if (err) err(payload)
                else toast(payload)
            })
        }
        function get(path, ok, err) { handle(api.get(path), ok, err) }
        function send(method, path, body, ok, err) { handle(api.request(method, path, body === undefined || body === null ? "" : JSON.stringify(body)), ok, err) }

        function toast(msg) { toastText.text = msg; toastBox.opacity = 1; toastTimer.restart() }

        // ------------------------------------------------------------ navigation
        function push(url, props) { return nav.push(Qt.resolvedUrl(url), props || {}) }
        function back() { if (nav.depth > 1) nav.pop(); }
        function home() { nav.clear(); push("HomePage.qml") }

        function openItem(item) {
            if (!item) return
            if (item.type === "series" || item.tvdbId && !item.type) push("DetailsPage.qml", { kind: "series", tvdbId: item.tvdbId || 0, tmdbId: item.tmdbId || 0 })
            else push("DetailsPage.qml", { kind: "movie", tmdbId: item.tmdbId || item.id || 0 })
        }
        /** target: {kind, id, title, poster, parentTvdbId, root}; start in seconds. */
        function play(target, start) { push("PlayerPage.qml", { target: target, start: start || 0 }) }

        function progressOf(kind, id) {
            var e = watchDoc.progress ? watchDoc.progress[kind + ":" + id] : null
            return e && e.p ? e.p : null
        }
        function watched(kind, id) {
            var m = watchDoc.marks ? watchDoc.marks[kind + ":" + id] : null
            return !!(m && m.w)
        }
        function useProfile(p) {
            api.useProfile(JSON.stringify(p))
            get("/api/health", function (h) { health = h }, function () {})
            refreshWatch()
            home()
        }
        function refreshWatch(done) { get("/api/watch", function (d) { watchDoc = d || ({ marks: {}, progress: {} }); if (done) done() }, function () { if (done) done() }) }

        // ------------------------------------------------------------ start
        function start() {
            if (!api.configured) { nav.clear(); push("SetupPage.qml"); return }
            nav.clear(); push("ConnectPage.qml")
        }
        function connected(h) {
            health = h
            if (api.setting("crashNotice")) {
                api.setSetting("crashNotice", "")
                toast("Video stopped unexpectedly last time: hardware video decoding is now off (Settings).")
            }
            handle(api.checkUpdate(), function (u) { if (u.available) toast("streaminc " + u.version + " is ready: Settings → Update") }, function () {})
            get("/api/profiles", function (p) {
                nav.clear()
                if (p.profiles && p.profiles.length > 1 && !api.setting("skipProfiles")) push("ProfilesPage.qml", { list: p })
                else push("HomePage.qml")
            }, function () { nav.clear(); push("HomePage.qml") })
        }

        // The one video player of the app (movies, episodes, Live TV): made once, shown behind the player screens.
        property alias video: theVideo
        MpvVideo { id: theVideo; objectName: "video"; anchors.fill: parent; visible: false }

        StackView {
            id: nav
            objectName: "nav"
            anchors.fill: parent
            focus: true
            pushEnter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 160 } }
            pushExit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 160 } }
            popEnter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 160 } }
            popExit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 160 } }
            replaceEnter: pushEnter; replaceExit: pushExit
            onCurrentItemChanged: if (currentItem) currentItem.forceActiveFocus()
        }

        Keys.onPressed: (e) => {
            if (Theme.isBack(e.key) && e.key !== Qt.Key_Backspace && nav.depth > 1) { nav.pop(); e.accepted = true }
        }

        Rectangle {
            id: toastBox
            opacity: 0
            Behavior on opacity { NumberAnimation { duration: 200 } }
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 80 }
            width: Math.min(1500, toastText.implicitWidth + 80); height: toastText.height + 40; radius: 20
            color: Theme.navy700; border.color: Theme.navy600
            z: 100
            Text { id: toastText; anchors.centerIn: parent; width: Math.min(1420, implicitWidth); color: Theme.textHi; font.pixelSize: 28; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter }
            Timer { id: toastTimer; interval: 4500; onTriggered: toastBox.opacity = 0 }
        }

        Component.onCompleted: Qt.callLater(start)   // after `app` is visible to every page
    }
}
