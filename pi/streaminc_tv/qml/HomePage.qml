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
        // v2.0: new episodes of the series this profile is watching (Just arrived / your series with a NEW badge)
        var mine = {}
        prog.forEach(function (w) { if (w.target.parentTvdbId) mine[w.target.parentTvdbId] = true })
        if (app.on("hupnew") && Object.keys(mine).length) {
            var seen = {}, fresh = []
            ;((disc && disc.rows) || []).concat([{ items: (lib && lib.series) || [] }]).forEach(function (r) {
                (r.items || []).forEach(function (i) { var id = i.tvdbId || (i.type === "series" ? i.id : 0)
                    if (id && mine[id] && i.badge && !seen[id]) { seen[id] = true; fresh.push(i) } }) })
            if (fresh.length) out.push({ title: "New episodes for you", key: "upnew", items: fresh })
        }
        if (app.on("hbecause") && because && because.items.length) out.push({ title: "Because you watched " + because.title, key: "because", items: because.items })
        if (app.on("htonight") && lib) {      // films on your server that fit tonight: when each one would end
            var now = (lib.movies || []).filter(function (m) { return m.hasFile && m.runtime > 0 && !app.watched("movie", m.tmdbId) })
            if (now.length) out.push({ title: "Start now, see when it ends", key: "tonight", ends: true, items: now.slice(0, 20) })
        }
        rest.forEach(function (r) { out.push(discRow(r)) })
        if (lib) {
            if ((lib.movies || []).length) out.push({ title: "Your movies", items: lib.movies.slice().sort(function (a, b) { return (a.title || "").localeCompare(b.title || "") }) })
            if ((lib.series || []).length) out.push({ title: "Your series", items: lib.series.slice().sort(function (a, b) { return (a.title || "").localeCompare(b.title || "") }) })
        }
        if (disc && disc.hero && disc.hero.length && !heroes.length) heroes = disc.hero.filter(function (h) { return h && h.fanart }).slice(0, 8)
        out.forEach(function (r) { if (!r.key) r.key = r.kind || r.title })
        var lay = app.watchDoc.layout || {}
        if (app.on("hedit")) {
            out = out.filter(function (r) { return (lay.hidden || []).indexOf(r.key) < 0 })
            var order = lay.order || []
            out = out.map(function (r, n) { return { r: r, n: n } }).sort(function (a, b) {
                var x = order.indexOf(a.r.key), y = order.indexOf(b.r.key)
                return (x < 0 ? 1000 + a.n : x) - (y < 0 ? 1000 + b.n : y) }).map(function (o) { return o.r })
        }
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
    // "Because you watched X": the last film or series you finished (or loved), and titles like it
    property var because: null
    function loadBecause() {
        if (!app.on("hbecause")) return
        var marks = app.watchDoc.marks || {}, rates = app.watchDoc.rates || {}, best = null
        var films = {}
        ;((lib && lib.movies) || []).forEach(function (m) { films[m.tmdbId] = m })
        for (var k in marks) {      // the newest film you finished (a ♥♥ "love it" wins; "not for me" never counts)
            var m = marks[k], id = k.indexOf("movie:") === 0 ? k.slice(6) : ""
            if (!m || !m.w || !films[id] || (rates[k] && rates[k].r === 0)) continue
            var score = (m.at || 0) + (rates[k] && rates[k].r === 2 ? 1e13 : 0)
            if (!best || score > best.score) best = { score: score, t: { kind: "movie", tmdbId: films[id].tmdbId, title: films[id].title } }
        }
        if (!best || (because && because.key === best.t.tmdbId)) return
        var t = best.t
        app.get("/api/similar/" + (t.kind === "movie" ? "movie" : "tv") + "/" + t.tmdbId, function (d) {
            page.because = { key: t.tmdbId, title: t.title, items: ((d && d.items) || []).slice(0, 20) }; page.build() }, function () {})
    }
    function greeting() {      // Control → Welcome
        if (app.look.welcome === false || !api.profileName) return ""
        var h = new Date().getHours()
        return (h < 5 ? "Good night, " : h < 12 ? "Good morning, " : h < 18 ? "Good afternoon, " : "Good evening, ") + api.profileName
    }
    // the calm news line beside the greeting: downloads, new episodes for you
    property string news: ""
    function loadNews() {
        if (!app.on("hstatus")) { news = ""; return }
        var bits = []
        var nf = rows.filter(function (r) { return r.key === "upnew" })[0]
        if (nf) bits.push(nf.items.length + (nf.items.length === 1 ? " series has" : " series have") + " new episodes")
        if (!app.canDownload) { news = bits.join(" · "); return }
        app.get("/api/activity", function (a) {
            var n = ((a && a.downloading) || []).length
            if (n) bits.unshift("↓ " + n + " downloading")
            page.news = bits.join(" · ")
        }, function () { page.news = bits.join(" · ") })
    }
    // Edit Home (Menu on a row): hide it, move it; kept per profile on the bridge (every box sees the same Home)
    function saveLayout(hidden, order) {
        var lay = { hidden: hidden, order: order, at: Date.now() }
        app.watchDoc.layout = lay
        app.send("PUT", "/api/watch", { layout: lay }, function (d) { if (d) app.watchDoc = d; page.build() }, function (m) { app.toast(m) })
        build()
    }
    function editRow(action) {
        var r = rows[list.currentIndex]; if (!r) return
        var lay = app.watchDoc.layout || {}, hidden = (lay.hidden || []).slice(), keys = rows.map(function (x) { return x.key }), i = list.currentIndex
        if (action === "hide") { hidden.push(r.key); app.toast("Hidden: " + r.title + ". Menu → Show all rows brings it back") }
        else if (action === "up" && i > 0) { keys.splice(i - 1, 0, keys.splice(i, 1)[0]); list.currentIndex = i - 1 }
        else if (action === "down" && i < keys.length - 1) { keys.splice(i + 1, 0, keys.splice(i, 1)[0]); list.currentIndex = i + 1 }
        else if (action === "all") { hidden = []; keys = [] }
        saveLayout(hidden, keys)
    }
    function load() {
        var pending = 3
        function one() { if (--pending === 0) { loading = false; loadBecause() } build(); if (pending === 0) loadNews() }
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
            captionOf: modelData.ends ? function (it) { return Theme.time(it.runtime * 60).replace(/:00$/, "") + " · " + app.ends(it.runtime * 60) } : null
            onActivated: (item) => page.activate(modelData, item)
        }
        Keys.onPressed: (e) => { if (Theme.isMenu(e.key) && app.on("hedit") && currentIndex >= 0) { editor.open(); e.accepted = true } }
        Keys.onUpPressed: (e) => { if (currentIndex <= 0) { if (page.heroes.length) banner.forceActiveFocus(); else top.focusIt() } else currentIndex-- }
    }

    Text {     // the news line, quietly beside the top bar
        objectName: "homeNews"
        visible: text !== ""
        anchors { right: parent.right; rightMargin: Theme.edge; top: parent.top; topMargin: 122 }
        text: [page.greeting(), page.news].filter(function (x) { return x }).join("   ·   "); color: Theme.muted; font.pixelSize: 24
    }
    Text {
        visible: page.inRows && app.on("hedit")
        anchors { right: parent.right; rightMargin: Theme.edge; top: list.top; topMargin: 4 }
        text: "☰ Menu  Edit Home"; color: Theme.muted; font.pixelSize: 22; z: 2
    }
    // Edit Home: a small panel over the row you're on
    FocusScope {
        id: editor
        objectName: "homeEditor"
        visible: false; z: 20
        anchors.centerIn: parent; width: 760; height: col.height + 80
        function open() { visible = true; first.forceActiveFocus() }
        function close() { visible = false; list.forceActiveFocus() }
        function act(a) { close(); page.editRow(a) }
        Rectangle { anchors.fill: parent; radius: 24; color: Theme.navy800; border.color: Theme.navy600 }
        Column {
            id: col; anchors.centerIn: parent; spacing: 16; width: 640
            Text { text: "Edit Home · " + (page.rows[list.currentIndex] ? page.rows[list.currentIndex].title : ""); color: Theme.textHi; font.pixelSize: 30; font.weight: Font.DemiBold; width: parent.width; elide: Text.ElideRight }
            Btn { id: first; width: parent.width; text: "Move this row up"; KeyNavigation.down: b2; onClicked: editor.act("up") }
            Btn { id: b2; width: parent.width; text: "Move this row down"; KeyNavigation.up: first; KeyNavigation.down: b3; onClicked: editor.act("down") }
            Btn { id: b3; width: parent.width; text: "Hide this row"; KeyNavigation.up: b2; KeyNavigation.down: b4; onClicked: editor.act("hide") }
            Btn { id: b4; width: parent.width; text: "Show all rows, first order"; KeyNavigation.up: b3; onClicked: editor.act("all") }
        }
        Keys.onPressed: (e) => { if (Theme.isBack(e.key) || Theme.isMenu(e.key)) { editor.close(); e.accepted = true } }
    }
}
