import QtQuick
import QtQuick.Controls

// Home: Continue watching, Recently added, your movies and series, and the Discover rows.
FocusScope {
    id: page
    property var rows: []
    property var hero: null
    property bool loading: true
    property var lib: null
    property var disc: null

    function build() {
        var out = []
        var prog = []
        var p = app.watchDoc.progress || {}
        for (var k in p) if (p[k] && p[k].p && p[k].p.target) prog.push(p[k].p)
        prog.sort(function (a, b) { return (b.updatedAt || 0) - (a.updatedAt || 0) })
        if (prog.length) out.push({ title: "Continue watching", kind: "continue", wide: false, items: prog.slice(0, 20).map(function (w) {
            return { title: w.target.title, poster: w.target.poster, progress: w.durationMs > 0 ? w.positionMs / w.durationMs : 0, entry: w } }) })
        if (lib) {
            var all = (lib.movies || []).concat(lib.series || []).filter(function (m) { return m.addedAt })
            all.sort(function (a, b) { return (b.addedAt || 0) - (a.addedAt || 0) })
            if (all.length) out.push({ title: "Recently added", items: all.slice(0, 24) })
            if ((lib.movies || []).length) out.push({ title: "Movies on the server", items: lib.movies.slice().sort(function (a, b) { return (a.title || "").localeCompare(b.title || "") }) })
            if ((lib.series || []).length) out.push({ title: "Series on the server", items: lib.series.slice().sort(function (a, b) { return (a.title || "").localeCompare(b.title || "") }) })
        }
        if (disc) {
            for (var i = 0; i < (disc.rows || []).length; i++) if (disc.rows[i].items && disc.rows[i].items.length)
                out.push({ title: disc.rows[i].title, items: disc.rows[i].items, wide: disc.rows[i].style === "wide" })
            if (!hero && disc.hero && disc.hero.length) hero = disc.hero[0]
        }
        var keep = list.currentIndex
        rows = out
        if (keep >= 0 && keep < out.length) list.currentIndex = keep
    }
    function load() {
        var pending = 3
        function one() { if (--pending === 0) loading = false; build() }
        app.refreshWatch(one)
        app.get("/api/library", function (d) { lib = d; one() }, function (m) { app.toast(m); one() })
        app.get("/api/discover", function (d) { disc = d; one() }, function () { one() })
    }
    function activate(row, item) {
        if (row.kind === "continue") {
            var w = item.entry, t = w.target
            if (t.kind === "movie") app.push("DetailsPage.qml", { kind: "movie", tmdbId: t.id })
            else app.push("EpisodeInfoPage.qml", { entry: w })     // like a movie: Resume, Play from start…
            return
        }
        app.openItem(item)
    }
    Component.onCompleted: load()
    property bool opened: false
    // opened from the top bar (or at start): the top bar keeps the remote, ↓ goes into the rows;
    // back from a title: the rows, where you were
    StackView.onActivated: { app.refreshWatch(build); if (opened) list.forceActiveFocus(); else { opened = true; top.focusIt() } }

    Image {
        id: backdrop
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        opacity: 0.35
        property var cur: list.currentItem && list.currentItem.currentMedia ? list.currentItem.currentMedia : page.hero
        source: cur && cur.fanart ? api.asset(cur.fanart) : ""
        sourceSize.width: 1280
    }
    Rectangle { anchors.fill: parent; gradient: Gradient { GradientStop { position: 0; color: "#80060C1C" } GradientStop { position: 0.55; color: "#F0060C1C" } GradientStop { position: 1; color: Theme.navy950 } } }

    TopBar { id: top; current: "home"; Keys.onDownPressed: { list.currentIndex = 0; list.forceActiveFocus() } }   // ↓ the first row

    Column {
        id: info
        x: Theme.edge; y: 140; width: 1100; spacing: 12
        property var m: backdrop.cur
        Text { text: info.m ? (info.m.title || "") : ""; color: Theme.textHi; font.pixelSize: 56; font.weight: Font.Bold; elide: Text.ElideRight; width: parent.width }
        Text {
            text: info.m ? [info.m.year || "", (info.m.genres || []).slice(0, 3).join(" · "), info.m.rating ? "★ " + Number(info.m.rating).toFixed(1) : ""].filter(function (x) { return x !== "" }).join("   ") : ""
            color: Theme.gold; font.pixelSize: 26
        }
        RatingsRow { meta: page.ratingsFor }
        Text { text: info.m ? (info.m.overview || "") : ""; color: Theme.textBody; font.pixelSize: 26; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; width: parent.width }
        onMChanged: ratingsTimer.restart()
    }
    // the ratings of the title you're on: asked once you stop moving, remembered per title
    property var ratingsFor: null
    property var ratingsCache: ({})
    Timer {
        id: ratingsTimer; interval: 500
        onTriggered: {
            var m = info.m
            if (!m || !m.tmdbId) { page.ratingsFor = null; return }
            var key = (m.type === "series" ? "tv" : "movie") + "/" + m.tmdbId
            if (page.ratingsCache[key]) { page.ratingsFor = page.ratingsCache[key]; return }
            page.ratingsFor = null
            app.get("/api/meta/" + key, function (r) { page.ratingsCache[key] = r; if (info.m === m) page.ratingsFor = r }, function () {})
        }
    }

    Text { visible: page.loading && page.rows.length === 0; anchors.centerIn: parent; text: "Loading…"; color: Theme.muted; font.pixelSize: 32 }

    ListView {
        id: list
        objectName: "homeRows"
        footer: Item { width: 1; height: 260 }     // room under the last row: it shows whole
        focus: true
        anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 470; bottom: parent.bottom }
        clip: true
        spacing: 16
        model: page.rows
        highlightMoveDuration: 220
        preferredHighlightBegin: 0; preferredHighlightEnd: 120
        highlightRangeMode: ListView.StrictlyEnforceRange
        cacheBuffer: 1200
        delegate: MediaRow {
            property var currentMedia: { var l = rowList(); return l && l.currentIndex >= 0 && modelData.items[l.currentIndex] ? (modelData.kind === "continue" ? null : modelData.items[l.currentIndex]) : null }
            function rowList() { for (var i = 0; i < children.length; i++) if (children[i].objectName === "rowList") return children[i]; return null }
            title: modelData.title
            items: modelData.items
            wide: !!modelData.wide
            focus: ListView.isCurrentItem
            progressOf: modelData.kind === "continue" ? function (it) { return it.progress } : null
            onActivated: (item) => page.activate(modelData, item)
        }
        Keys.onUpPressed: (e) => { if (currentIndex <= 0) top.focusIt(); else currentIndex-- }
    }
}
