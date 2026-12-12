import QtQuick
import QtQuick.Window
import QtQuick.Controls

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
        property var arrivalsSeen: null      // Just arrived titles already announced (Home)
        // v2.0: the look and the feature switches from the setup page (Control); on("hedit") = that feature is on
        property var look: api && api.look ? JSON.parse(api.look) : ({})
        function on(k) { return (look.off || []).indexOf(k) < 0 }
        readonly property int motion: look.motion === false ? 0 : 160
        function ends(seconds) { return "ends " + Theme.clock(Date.now() / 1000 + Math.max(0, seconds || 0)) }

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
            if (item.type === "collection") { push("CollectionPage.qml", { collectionId: item.id || item.tmdbId || 0 }); return }
            if (item.type === "series" || item.tvdbId && !item.type) push("DetailsPage.qml", { kind: "series", tvdbId: item.tvdbId || 0, tmdbId: item.tmdbId || 0 })
            else push("DetailsPage.qml", { kind: "movie", tmdbId: item.tmdbId || item.id || 0 })
        }
        /** target: {kind, id, title, poster, parentTvdbId, root}; start in seconds. */
        // ------------------------------------------------------------ music (sound only: browse while it plays)
        property var musicQueue: []
        readonly property bool musicOn: player.running && player.music
        readonly property var nowSong: musicOn && player.playlistPos >= 0 && player.playlistPos < musicQueue.length ? musicQueue[player.playlistPos] : null
        function playMusic(songs, index, shuffle) {
            var list = (songs || []).filter(function (s) { return s && (s.id || s.stream) })
            if (!list.length) { toast("Nothing to play"); return }
            var start = Math.max(0, Math.min(index || 0, list.length - 1))
            if (shuffle) {
                for (var i = list.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = list[i]; list[i] = list[j]; list[j] = t }
                start = 0
            }
            musicQueue = list
            player.playMusic(JSON.stringify(list.map(function (s) { return app.songUrl(s) })), start)
            push("NowPlayingPage.qml")
        }
        Connections {
            target: player
            function onChanged() {     // count a play on the music server (most played, history) once per song
                var s = app.nowSong
                if (s && s.id && !s.stream && app.lastScrobbled !== player.playlistPos + ":" + s.id) {
                    app.lastScrobbled = player.playlistPos + ":" + s.id
                    app.send("POST", "/api/music/played/" + s.id, null, function () {}, function () {})
                }
            }
        }
        property string lastScrobbled: ""
        function songUrl(s) { return s.stream ? (s.stream.indexOf("http") === 0 ? s.stream : api.relay(s.stream)) : api.relay("/music/stream/" + s.id) }
        function musicTime(sec) { sec = Math.max(0, Math.floor(sec || 0)); return Math.floor(sec / 60) + ":" + (sec % 60 < 10 ? "0" : "") + (sec % 60) }
        // tiles for MusicRow (title / subtitle / picture), keeping what opening them needs
        function albumTiles(list) { return (list || []).map(function (a) { return { go: "album", id: a.id, cover: a.cover, title: a.name, subtitle: [a.artist, a.year].filter(function (x) { return x }).join(" · ") } }) }
        function artistTiles(list) { return (list || []).map(function (a) { return { go: "artist", id: a.id, cover: a.cover, title: a.name, subtitle: a.albumCount ? a.albumCount + " albums" : "", round: true } }) }
        function catalogArtistTiles(list) { return (list || []).filter(function (a) { return a.id || a.foreignArtistId }).map(function (a) { return { go: "catalogArtist", id: a.foreignArtistId || a.id, cover: a.image, title: a.name, subtitle: a.following ? "★ Following" : (a.subtitle || ""), round: true } }) }
        function releaseDay(d) { return d && d.length >= 10 ? d.slice(0, 10) : "" }
        function today() { var t = new Date(); return t.getFullYear() + "-" + (t.getMonth() < 9 ? "0" : "") + (t.getMonth() + 1) + "-" + (t.getDate() < 10 ? "0" : "") + t.getDate() }
        function catalogAlbumTiles(list, releases) {
            return (list || []).map(function (a) {
                var sub
                if (a.complete || (releases && a.inLibrary)) sub = "✓ In your library"
                else if (releases) sub = [a.artist, releaseDay(a.releaseDate) > today() ? "Out " + releaseDay(a.releaseDate) : (a.releaseDate ? "Released " + releaseDay(a.releaseDate) : "")].filter(function (x) { return x }).join(" · ")
                else if (a.tracksOnDisk > 0) sub = a.tracksOnDisk + "/" + a.tracks + " tracks · OK = get the rest"
                else sub = [a.year, a.type].filter(function (x) { return x }).join(" · ") + "  ·  OK = get"
                return { go: "getAlbum", album: a, cover: a.cover, title: a.title, subtitle: sub }
            })
        }
        // "Get album": aurral fetches it; a note says what happened
        function getAlbum(a, done) {
            if (a.complete || a.inLibrary) { toast("Already in your library: " + a.title); return }
            if (releaseDay(a.releaseDate) > today() && a.foreignArtistId) { push("MusicCatalogArtistPage.qml", { artistId: a.foreignArtistId }); return }   // not out yet: follow the artist
            send("POST", "/api/music/request", { kind: "album", id: a.foreignAlbumId, title: a.title, artist: a.artist, cover: a.cover, artistId: a.foreignArtistId || "" },
                 function (r) { toast(r && r.state === "already" ? "Already in your library: " + a.title : r && r.state === "downloading" ? "Already downloading: " + a.title : "Requested " + a.title + ": aurral is fetching it"); if (done) done() },
                 function (m) { toast("Couldn't request: " + m) })
        }
        // what OK on a music tile does
        function openMusic(t, index, all) {
            if (!t) return
            if (t.go === "album") push("MusicTracksPage.qml", { kind: "album", itemId: t.id })
            else if (t.go === "playlist") push("MusicTracksPage.qml", { kind: "playlist", itemId: t.id })
            else if (t.go === "discover") push("MusicTracksPage.qml", { kind: "discover", itemId: t.id })
            else if (t.go === "artist") push("MusicGridPage.qml", { mode: "artist", itemId: t.id })
            else if (t.go === "catalogArtist") push("MusicCatalogArtistPage.qml", { artistId: t.id })
            else if (t.go === "getAlbum") getAlbum(t.album)
            else if (t.go === "song") playMusic(all.map(function (x) { return x.song }), index)
            else if (t.go === "note") toast(t.note)
        }

        function play(target, start, extra) { push("PlayerPage.qml", { target: target, start: start || 0, extra: extra || ({}) }) }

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
            handle(api.checkUpdate(), function (u) { if (u.available) toast("streaminc " + u.version + " is ready: Settings → Update") }, function () {})
            get("/api/profiles", function (p) {
                nav.clear()
                if (p.profiles && p.profiles.length > 1 && !api.setting("skipProfiles")) push("ProfilesPage.qml", { list: p })
                else push("HomePage.qml")
            }, function () { nav.clear(); push("HomePage.qml") })
        }

        StackView {
            id: nav
            objectName: "nav"
            anchors.fill: parent
            focus: true
            pushEnter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: app.motion } }
            pushExit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: app.motion } }
            popEnter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: app.motion } }
            popExit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: app.motion } }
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

        // the screensaver (after Control's minutes without the remote; never over a film) and the player's sleep timer
        property int saverAfter: (api ? api.screensaverMinutes : 0) * 60
        property string sleeping: ""        // "now" / "end": the player's sleep timer is stopping this one
        Timer {
            interval: 5000; repeat: true
            running: typeof idle !== "undefined" && idle !== null && app.saverAfter > 0
            onTriggered: if (!idle.saver && (!player.running || player.music) && idle.idleSeconds() >= app.saverAfter) idle.saver = true
        }
        Connections {
            target: player
            function onChanged() { if (player.running && !player.music && typeof idle !== "undefined" && idle) idle.poke() }
            function onAsked(what, arg) {
                if (what !== "sleep") return
                app.sleeping = arg === "now" || arg === "end" ? arg : ""
                if (arg === "now") player.stop()
            }
            function onFinished(reason) {
                if (app.sleeping === "now" || (app.sleeping === "end" && reason === "eof")) Qt.callLater(app.goToSleep)
                else app.sleeping = ""
            }
        }
        function goToSleep() {
            sleeping = ""
            toast("☾ Sleep timer: stopped")
            if (api.sleepTv === "standby") api.tvStandby()
            if (typeof idle !== "undefined" && idle && saverAfter > 0) idle.saver = true
        }
        Screensaver { }

        Component.onCompleted: Qt.callLater(start)   // after `app` is visible to every page
    }
}
