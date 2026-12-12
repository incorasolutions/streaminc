import QtQuick

// What to watch (JustWatch-style): browse everything, not only what's on your server — movies or series, sorted,
// with genre / decade / rating / streaming-service filters. OK opens a title (download it like any other).
FocusScope {
    id: page
    property var o: null                    // the bridge's options: sorts, genres, decades, ratings, services
    property string kind: "movie"
    property string sort: "popular"
    property string genre: ""
    property string decade: ""
    property string rating: ""
    property string service: ""
    property var items: []                  // the titles (added to, never replaced: posters on screen stay as they are)
    ListModel { id: shown }                 // one entry per title, appended as pages come in
    property int pageNo: 0
    property int total: 1
    property bool loading: false
    property string error: ""
    property string picker: ""              // which filter list is open

    Component.onCompleted: { top.focusIt(); load0() }   // the top bar keeps the remote; ↓ the tabs, filters and titles
    function load0() { app.get("/api/explore/options", function (r) { page.o = r; if (r.sorts && r.sorts.length) page.sort = r.sorts[0].id; page.reload() },
                                   function (m) { page.error = m }) }
    function reload() { items = []; shown.clear(); pageNo = 0; total = 1; more() }
    function more() {
        if (loading || pageNo >= total) return
        loading = true
        var q = "?kind=" + kind + "&sort=" + sort + "&page=" + (pageNo + 1) + (genre ? "&genre=" + genre : "") + (decade ? "&decade=" + decade : "")
              + (rating ? "&rating=" + rating : "") + (service ? "&service=" + service : "")
        var want = q.replace(/&page=\d+/, "")
        app.get("/api/explore" + q, function (r) {
            if (want !== ("?kind=" + kind + "&sort=" + sort + (genre ? "&genre=" + genre : "") + (decade ? "&decade=" + decade : "") + (rating ? "&rating=" + rating : "") + (service ? "&service=" + service : ""))) { loading = false; return }   // filters changed meanwhile
            var seen = {}
            items.forEach(function (x) { seen[x.type + x.tmdbId] = 1 })
            ;(r.items || []).forEach(function (x) {
                if (seen[x.type + x.tmdbId]) return
                seen[x.type + x.tmdbId] = 1
                items.push(x); shown.append({ i: items.length - 1 })   // only new posters appear; nothing else moves
            })
            pageNo = r.page || pageNo + 1; total = r.totalPages || 1; loading = false; error = ""
        }, function (m) { loading = false; error = m })
    }
    function choices(which) {
        if (!o) return []
        if (which === "genre") return [{ id: "", name: "Any genre" }].concat(((kind === "movie" ? (o.genres || {}).movie : (o.genres || {}).tv) || []).map(function (g) { return { id: String(g.id), name: g.name } }))
        if (which === "decade") return [{ id: "", name: "Any year" }].concat((o.decades || []).map(function (d) { return { id: String(d), name: d + "s" } }))
        if (which === "rating") return [{ id: "", name: "Any rating" }].concat((o.ratings || []).map(function (r) { return { id: String(r), name: "★ " + r + "+" } }))
        return [{ id: "", name: "Anywhere" }].concat((o.services || []).map(function (s) { return { id: String(s.id), name: s.name } }))
    }
    function label(which, id) { var l = choices(which); for (var i = 0; i < l.length; i++) if (l[i].id === id) return l[i].name; return l.length ? l[0].name : "" }

    TopBar { id: top; current: "explore"; Keys.onDownPressed: tabs.focusFirst() }
    Column {
        id: head
        x: Theme.edge; y: top.height; spacing: 14
        Text { text: "What to watch"; color: Theme.textHi; font.pixelSize: 44; font.weight: Font.Bold }
        Text { text: "Everything, not just your server. Pick one and it downloads like any other title."; color: Theme.muted; font.pixelSize: 24 }
        BtnRow {
            id: tabs
            spacing: 14
            Btn { small: true; text: "Movies"; primary: page.kind === "movie"; onClicked: { page.kind = "movie"; page.genre = ""; page.reload() } }
            Btn { small: true; text: "Series"; primary: page.kind === "tv"; onClicked: { page.kind = "tv"; page.genre = ""; page.reload() } }
            Repeater {
                model: page.o ? page.o.sorts || [] : []
                Btn { small: true; text: modelData.name; primary: page.sort === modelData.id; onClicked: { page.sort = modelData.id; page.reload() } }
            }
            Keys.onUpPressed: top.focusIt()
            Keys.onDownPressed: filters.focusFirst()
        }
        BtnRow {
            id: filters
            spacing: 14
            Btn { small: true; text: page.label("genre", page.genre) + "  ▾"; primary: page.genre !== ""; onClicked: page.picker = "genre" }
            Btn { small: true; text: page.label("decade", page.decade) + "  ▾"; primary: page.decade !== ""; onClicked: page.picker = "decade" }
            Btn { small: true; text: page.label("rating", page.rating) + "  ▾"; primary: page.rating !== ""; onClicked: page.picker = "rating" }
            Btn { small: true; text: (page.service === "" ? "Popular anywhere" : "Popular on " + page.label("service", page.service)) + "  ▾"; primary: page.service !== ""; onClicked: page.picker = "service" }
            Btn { small: true; text: "✕  Clear"; visible: page.genre !== "" || page.decade !== "" || page.rating !== "" || page.service !== ""
                  onClicked: { page.genre = ""; page.decade = ""; page.rating = ""; page.service = ""; page.reload(); filters.focusFirst() } }
            // v2.0 Pick for me: one title from what's shown, on your server first, not watched yet
            Btn { small: true; text: "🎲  Pick for me"; visible: app.on("wpick") && page.items.length > 0
                  onClicked: {
                      var fresh = page.items.filter(function (t) { return !app.watched(t.type === "series" ? "series" : "movie", t.type === "series" ? t.tvdbId : t.tmdbId) })
                      var mine = fresh.filter(function (t) { return t.hasFile })
                      var pool = mine.length ? mine : (fresh.length ? fresh : page.items)
                      app.openItem(pool[Math.floor(Math.random() * pool.length)])
                  } }
            Keys.onUpPressed: tabs.focusFirst()
            Keys.onDownPressed: if (grid.count) grid.forceActiveFocus()
        }
    }
    Text {
        x: Theme.edge; y: head.y + head.height + 40; color: page.error ? Theme.softRed : Theme.muted; font.pixelSize: 30
        visible: shown.count === 0
        text: page.error ? "Couldn't load: " + page.error : page.loading || !page.o ? "Loading…" : "Nothing matches these filters."
    }
    GridView {
        id: grid
        x: Theme.edge - 10; y: head.y + head.height + 24; width: 1920 - 2 * Theme.edge + 20; height: 1080 - y
        clip: true
        cellWidth: 254; cellHeight: 470
        model: shown
        highlightMoveDuration: 150
        preferredHighlightBegin: 30; preferredHighlightEnd: 480; highlightRangeMode: GridView.ApplyRange
        delegate: Item {
            width: grid.cellWidth; height: grid.cellHeight
            property var t: page.items[model.i]
            Poster {
                x: 17; y: 20; item: parent.t
                focused: parent.GridView.isCurrentItem && grid.activeFocus
                caption: !parent.t ? "" : [parent.t.year || "", parent.t.rating ? "★ " + parent.t.rating : "", parent.t.hasFile ? "● on disk" : ""].filter(function (x) { return x !== "" }).join("  ")
            }
        }
        onCurrentIndexChanged: if (currentIndex >= count - 21) page.more()    // three rows ahead: there before you are
        Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { app.openItem(page.items[currentIndex]); e.accepted = true } }
        Keys.onUpPressed: (e) => { if (currentIndex < Math.floor(width / cellWidth)) filters.focusFirst(); else moveCurrentIndexUp() }
    }
    // the open filter list
    Rectangle {
        anchors.fill: parent; color: "#C0000000"; visible: page.picker !== ""
        Rectangle {
            anchors.centerIn: parent; width: 700; height: Math.min(900, plist.count * 76 + 60); radius: 20; color: Theme.navy850
            ListView {
                id: plist
                anchors.fill: parent; anchors.margins: 30
                clip: true; spacing: 6
                model: page.picker ? page.choices(page.picker) : []
                highlightMoveDuration: 100
                delegate: Rectangle {
                    property bool on: ListView.isCurrentItem
                    width: plist.width; height: 70; radius: 12; color: on ? Theme.textHi : "transparent"
                    Text { x: 20; anchors.verticalCenter: parent.verticalCenter; text: modelData.name; font.pixelSize: 28; color: parent.on ? Theme.navy950 : Theme.textHi }
                }
                Keys.onPressed: (e) => {
                    if (Theme.isOk(e.key) && currentIndex >= 0) {
                        var v = model[currentIndex].id, w = page.picker
                        if (w === "genre") page.genre = v; else if (w === "decade") page.decade = v; else if (w === "rating") page.rating = v; else page.service = v
                        page.picker = ""; page.reload(); filters.focusFirst(); e.accepted = true
                    } else if (Theme.isBack(e.key)) { page.picker = ""; filters.focusFirst(); e.accepted = true }
                }
            }
        }
    }
    onPickerChanged: if (picker !== "") { plist.currentIndex = 0; plist.forceActiveFocus() }
}
