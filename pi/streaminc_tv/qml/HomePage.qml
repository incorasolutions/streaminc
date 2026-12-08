import QtQuick
import QtQuick.Controls

// Home: a big rotating banner of what's hot, then Continue watching, what's trending and new (in cinemas, on
// streaming, new episodes…), and your own server lower down.
FocusScope {
    id: page
    property var rows: []
    property var heroes: []          // the banner: hot titles with a big picture (the bridge's daily pick)
    property int heroAt: 0
    readonly property int heroCount: heroes.length
    readonly property var hero: heroes.length ? heroes[heroAt % heroes.length] : null
    readonly property bool inRows: list.activeFocus
    property bool loading: true
    property var lib: null
    property var disc: null

    // What's hot first (the bridge's daily discovery rows), your own server lower down.
    readonly property var hotOrder: ["Just arrived", "This week", "Top 10 today", "New episodes today", "In cinemas now", "New on streaming this week",
                                     "Top 10 series today", "Trending series this week", "New series", "Most anticipated movies", "Upcoming series", "Coming soon to cinemas"]
    readonly property var renames: ({ "Top 10 today": "Trending today", "Top 10 series today": "Trending series today" })
    function build() {
        var out = []
        var prog = []
        var p = app.watchDoc.progress || {}
        for (var k in p) if (p[k] && p[k].p && p[k].p.target) prog.push(p[k].p)
        prog.sort(function (a, b) { return (b.updatedAt || 0) - (a.updatedAt || 0) })
        if (prog.length) out.push({ title: "Continue watching", kind: "continue", wide: false, items: prog.slice(0, 20).map(function (w) {
            return { title: w.target.title, poster: w.target.poster, progress: w.durationMs > 0 ? w.positionMs / w.durationMs : 0, entry: w } }) })
        var drows = ((disc && disc.rows) || []).filter(function (r) { return r.items && r.items.length })
        function discRow(r) { return { title: page.renames[r.title] || r.title, items: r.items, wide: r.style === "wide" } }
        var hot = [], rest = []
        drows.forEach(function (r) { (hotOrder.indexOf(r.title) >= 0 ? hot : rest).push(r) })
        hot.sort(function (a, b) { return hotOrder.indexOf(a.title) - hotOrder.indexOf(b.title) })
        hot.forEach(function (r) { out.push(discRow(r)) })
        var recent = []
        if (lib) {
            recent = (lib.movies || []).concat(lib.series || []).filter(function (m) { return m.addedAt })
            recent.sort(function (a, b) { return (b.addedAt || 0) - (a.addedAt || 0) })
        }
        if (recent.length) out.push({ title: "Recently added on your server", items: recent.slice(0, 24) })
        rest.forEach(function (r) { out.push(discRow(r)) })
        if (lib) {
            if ((lib.movies || []).length) out.push({ title: "Your movies", items: lib.movies.slice().sort(function (a, b) { return (a.title || "").localeCompare(b.title || "") }) })
            if ((lib.series || []).length) out.push({ title: "Your series", items: lib.series.slice().sort(function (a, b) { return (a.title || "").localeCompare(b.title || "") }) })
        }
        if (disc && disc.hero && disc.hero.length && !heroes.length) heroes = disc.hero.filter(function (h) { return h && h.fanart }).slice(0, 8)
        var keep = list.currentIndex
        rows = out
        if (keep >= 0 && keep < out.length) list.currentIndex = keep
    }
    // "Severance S02E05 is ready": once for each title that arrives while the box is on (not for what was there at start)
    function announce(d) {
        var row = ((d && d.rows) || []).filter(function (r) { return r.title === "Just arrived" })[0]
        var keys = row ? row.items.map(function (i) { return (i.title || "") + "|" + (i.caption || "").split(" · ")[0] }) : []
        if (app.arrivalsSeen === null) { app.arrivalsSeen = keys; return }
        var fresh = row ? row.items.filter(function (i, n) { return app.arrivalsSeen.indexOf(keys[n]) < 0 }) : []
        app.arrivalsSeen = app.arrivalsSeen.concat(keys.filter(function (k) { return app.arrivalsSeen.indexOf(k) < 0 }))
        if (fresh.length === 1) app.toast("✨ " + fresh[0].title + (fresh[0].type === "series" ? " " + fresh[0].caption.split(" · ")[0] : "") + " is ready to watch")
        else if (fresh.length > 1) app.toast("✨ " + fresh.length + " new titles are ready: see Just arrived")
    }
    function load() {
        var pending = 3
        function one() { if (--pending === 0) loading = false; build() }
        app.refreshWatch(one)
        app.get("/api/library", function (d) { lib = d; one() }, function (m) { app.toast(m); one() })
        app.get("/api/discover", function (d) { disc = d; announce(d); one() }, function () { one() })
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
    // every 10 minutes while Home is open: fresh Just arrived / This week (and the "is ready" message)
    Timer { interval: 600000; repeat: true; running: page.visible
            onTriggered: app.get("/api/discover", function (d) { page.disc = d; page.announce(d); page.build() }, function () {}) }
    property bool opened: false
    // opened from the top bar (or at start): the top bar keeps the remote, ↓ goes into the rows;
    // back from a title: the rows, where you were
    StackView.onActivated: { app.refreshWatch(build); if (opened) list.forceActiveFocus(); else { opened = true; top.focusIt() } }
    function intoBanner() { if (heroes.length) banner.forceActiveFocus(); else { list.currentIndex = 0; list.forceActiveFocus() } }

    Image {
        id: backdrop
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        opacity: page.inRows ? 0.35 : 0.85
        Behavior on opacity { NumberAnimation { duration: 300 } }
        property var cur: page.inRows && list.currentItem && list.currentItem.currentMedia ? list.currentItem.currentMedia : page.hero
        source: cur && cur.fanart ? api.asset(cur.fanart) : ""
        sourceSize.width: 1280
    }
    Rectangle { anchors.fill: parent; gradient: Gradient { GradientStop { position: 0; color: "#80060C1C" } GradientStop { position: 0.55; color: "#F0060C1C" } GradientStop { position: 1; color: Theme.navy950 } } }
    Rectangle {      // the banner: the picture shows on the right, the words read on the left
        anchors.fill: parent; visible: !page.inRows
        gradient: Gradient { orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#E6060C1C" } GradientStop { position: 0.55; color: "#66060C1C" } GradientStop { position: 1; color: "#00060C1C" } }
    }

    TopBar { id: top; current: "home"; Keys.onDownPressed: page.intoBanner() }   // ↓ the banner, then the rows

    // The banner: ←/→ flip through, OK opens, it turns by itself every 9 s while you're not in the rows.
    FocusScope {
        id: banner
        objectName: "homeBanner"
        x: Theme.edge; y: 120; width: 1920 - 2 * Theme.edge; height: 480
        visible: !page.inRows && page.heroes.length > 0
        Timer { interval: 9000; repeat: true; running: banner.visible && page.heroes.length > 1; onTriggered: page.heroAt = (page.heroAt + 1) % page.heroes.length }
        Rectangle { anchors.fill: parent; radius: 18; color: "transparent"; border.width: banner.activeFocus ? 3 : 0; border.color: Theme.textHi; opacity: 0.5 }
        Column {
            x: 30; y: 40; width: 1100; spacing: 14
            Text { text: !page.hero ? "" : page.hero.inLibrary ? "✓ ON YOUR SERVER" : page.hero.upcoming ? "⏳ COMING " + Qt.formatDate(new Date(page.hero.releaseDate), "d MMM yyyy").toUpperCase() : "🔥 HOT RIGHT NOW"; color: Theme.gold; font.pixelSize: 24; font.weight: Font.DemiBold; font.letterSpacing: 2 }
            Text { text: page.hero ? (page.hero.title || "") : ""; color: Theme.textHi; font.pixelSize: 76; font.weight: Font.Bold; elide: Text.ElideRight; width: parent.width }
            Text {
                text: page.hero ? [page.hero.year || "", page.hero.type === "series" ? "Series" : "Movie", (page.hero.genres || []).slice(0, 3).join(" · "),
                                   page.hero.rating ? "★ " + Number(page.hero.rating).toFixed(1) : ""].filter(function (x) { return x !== "" }).join("   ") : ""
                color: Theme.gold; font.pixelSize: 28
            }
            RatingsRow { meta: page.ratingsFor }
            Text { text: page.hero ? (page.hero.overview || "") : ""; color: Theme.textBody; font.pixelSize: 28; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; width: parent.width }
            Text { text: banner.activeFocus ? "OK  More info     ◀ ▶  More titles" : ""; color: Theme.muted; font.pixelSize: 24 }
        }
        Row {      // which one of the banner's titles
            anchors { left: parent.left; leftMargin: 30; bottom: parent.bottom; bottomMargin: 10 }
            spacing: 10
            Repeater { model: page.heroes.length
                Rectangle { width: index === page.heroAt % Math.max(1, page.heroes.length) ? 36 : 12; height: 12; radius: 6
                            color: index === page.heroAt % Math.max(1, page.heroes.length) ? Theme.textHi : Theme.navy600
                            Behavior on width { NumberAnimation { duration: 200 } } } }
        }
        Keys.onPressed: (e) => {
            var n = page.heroes.length
            if (e.key === Qt.Key_Right && n) { page.heroAt = (page.heroAt + 1) % n; e.accepted = true }
            else if (e.key === Qt.Key_Left && n) { page.heroAt = (page.heroAt + n - 1) % n; e.accepted = true }
            else if (Theme.isOk(e.key) && page.hero) { app.openItem(page.hero); e.accepted = true }
            else if (e.key === Qt.Key_Down) { list.currentIndex = 0; list.forceActiveFocus(); e.accepted = true }
            else if (e.key === Qt.Key_Up) { top.focusIt(); e.accepted = true }
        }
    }

    Column {
        id: info
        x: Theme.edge; y: 140; width: 1100; spacing: 12
        visible: page.inRows || page.heroes.length === 0
        property var m: page.inRows || page.heroes.length === 0 ? backdrop.cur : page.hero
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
        anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: page.inRows || page.heroes.length === 0 ? 470 : 640; bottom: parent.bottom }
        Behavior on anchors.topMargin { NumberAnimation { duration: 220 } }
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
        Keys.onUpPressed: (e) => { if (currentIndex <= 0) { if (page.heroes.length) banner.forceActiveFocus(); else top.focusIt() } else currentIndex-- }
    }
}
