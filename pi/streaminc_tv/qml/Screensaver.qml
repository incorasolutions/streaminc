import QtQuick

// The screensaver (Control → TV boxes → Screensaver after): your films and series one by one — the big picture slowly
// moving, the poster, title, year · genres · rating and a few lines of the story — films and series taking turns.
// An empty library shows what's popular instead. The time, and the song when music plays. Any key closes it (that
// key does nothing else: see keys.py).
Item {
    id: saver
    objectName: "screensaver"
    anchors.fill: parent
    z: 1000
    readonly property bool on: typeof idle !== "undefined" && idle !== null && idle.saver
    opacity: on ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: 700 } }

    property var titles: []
    property int index: -1
    property var shown: null
    readonly property string title: shown ? shown.title || "" : ""
    property bool front: false          // which of the two pictures is on top
    property string clock: ""

    onOnChanged: if (on) start(); else { flip.stop(); clockTimer.stop() }

    function shuffled(list) {
        var a = (list || []).filter(function (m) { return m && m.fanart && m.title })
        for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = a[i]; a[i] = a[j]; a[j] = t }
        return a
    }
    function begin(list) { titles = list; index = -1; next(); flip.restart() }
    function start() {
        tick(); clockTimer.start()
        app.get("/api/library", function (d) {
            var movies = shuffled(d && d.movies), series = shuffled(d && d.series), mixed = []
            for (var i = 0; i < Math.max(movies.length, series.length); i++) {      // films and series take turns
                if (i < movies.length) mixed.push(movies[i])
                if (i < series.length) mixed.push(series[i])
            }
            if (mixed.length) { begin(mixed); return }
            app.get("/api/discover", function (p) {                                    // nothing yet: what's popular
                var all = (p && p.hero) || []
                ;((p && p.rows) || []).forEach(function (r) { all = all.concat(r.items || []) })
                begin(shuffled(all).slice(0, 40))
            }, function () { begin([]) })
        }, function () { begin([]) })
    }
    function next() {
        if (!titles.length) { shown = null; return }
        index = (index + 1) % titles.length
        shown = titles[index]
        var img = front ? picB : picA       // the one underneath gets the new picture, then fades in on top
        img.source = api.asset(shown.fanart)
        front = !front
        infoIn.restart()
    }
    function tick() { var d = new Date(); clock = (d.getHours() < 10 ? "0" : "") + d.getHours() + ":" + (d.getMinutes() < 10 ? "0" : "") + d.getMinutes() }
    function facts(m) {
        if (!m) return ""
        var g = (m.genres || []).slice(0, 3).join(", ")
        return [m.year ? String(m.year) : "", g, m.rating ? "★ " + Number(m.rating).toFixed(1) : ""].filter(function (x) { return x }).join("   ·   ")
    }

    Timer { id: flip; interval: 14000; repeat: true; onTriggered: saver.next() }
    Timer { id: clockTimer; interval: 10000; repeat: true; onTriggered: saver.tick() }

    Rectangle { anchors.fill: parent; color: "black" }

    component Slide: Image {
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        sourceSize.width: 1920
        property bool lead: false
        opacity: lead && status === Image.Ready ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 1800 } }
        onLeadChanged: if (lead) drift.restart()
        NumberAnimation on scale { id: drift; running: false; from: 1.0; to: 1.1; duration: 16000 }
    }
    Slide { id: picA; lead: saver.front }
    Slide { id: picB; lead: !saver.front }

    // darker on the left and at the bottom, where the words are
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#D0000000" } GradientStop { position: 0.55; color: "#40000000" } GradientStop { position: 1; color: "transparent" }
        }
    }
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 500
        gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: "#B0000000" } }
    }

    Item {
        id: info
        visible: !!saver.shown
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 96; rightMargin: 96; bottomMargin: 90 }
        height: 450
        NumberAnimation on opacity { id: infoIn; running: false; from: 0; to: 1; duration: 1400; easing.type: Easing.OutCubic }

        Rectangle {
            id: posterBox
            width: 300; height: 450; radius: 14; clip: true
            color: Theme.navy800
            visible: !!(saver.shown && saver.shown.poster)
            Image {
                anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 400
                source: saver.shown && saver.shown.poster ? api.asset(saver.shown.poster) : ""
            }
        }
        Column {
            anchors { left: posterBox.visible ? posterBox.right : parent.left; leftMargin: posterBox.visible ? 48 : 0; bottom: parent.bottom }
            width: 1050
            spacing: 14
            Text {
                text: saver.shown ? (saver.shown.type === "series" ? "SERIES" : "MOVIE") + (saver.shown.inLibrary === false ? "  ·  POPULAR NOW" : "  ·  ON YOUR SERVER") : ""
                color: Theme.accent; font.pixelSize: 24; font.bold: true; font.letterSpacing: 3
            }
            Text {
                width: parent.width; text: saver.title; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                color: "white"; font.pixelSize: 68; font.bold: true; style: Text.Raised; styleColor: "#80000000"
            }
            Text { text: saver.facts(saver.shown); visible: text !== ""; color: Theme.textHi; font.pixelSize: 30 }
            Text {
                width: parent.width; visible: text !== ""
                text: saver.shown && saver.shown.overview ? saver.shown.overview : ""
                wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight
                color: Theme.textBody; font.pixelSize: 28; lineHeight: 1.15
            }
        }
    }

    Column {
        anchors { right: parent.right; top: parent.top; rightMargin: 96; topMargin: 64 }
        spacing: 10
        Text {
            anchors.right: parent.right
            text: saver.clock; color: "white"; font.pixelSize: 72; font.weight: Font.Light
            style: Text.Raised; styleColor: "#80000000"
        }
        Text {
            anchors.right: parent.right
            visible: !!app.nowSong
            text: app.nowSong ? "♪  " + [app.nowSong.title, app.nowSong.artist].filter(function (x) { return x }).join(" · ") : ""
            color: Theme.accent; font.pixelSize: 30; font.bold: true
        }
    }
    Text {
        visible: !saver.titles.length
        anchors.centerIn: parent
        text: "streaminc"; color: Theme.textBody; font.pixelSize: 64; font.weight: Font.Light
    }
}
