import QtQuick

// An episode (from Continue watching, or another episode picked here): Resume where you stopped or Play from start
// (maybe you fell asleep), Subtitles, All episodes (the series, straight on this episode). Below: the season's
// episodes, Cast & crew and More like this — like a movie's page.
FocusScope {
    id: page
    property var entry: ({})                    // target, positionMs, durationMs, upNext
    readonly property var target: entry.target || ({})
    property var series: null
    property var ep: null
    property var meta: null
    property var rows: []                       // [{title, items, wide, kind}]
    readonly property real resumeAt: entry.upNext ? 0 : Math.max(0, (entry.positionMs || 0) / 1000 - 5)
    focus: true
    Component.onCompleted: {
        buttons.focusFirst()
        if (target.parentTvdbId) app.get("/api/series/" + target.parentTvdbId, function (s) {
            page.series = s
            var seasonEps = []
            for (var i = 0; i < (s.seasons || []).length; i++)
                for (var j = 0; j < (s.seasons[i].episodes || []).length; j++)
                    if (s.seasons[i].episodes[j].id === target.id) { page.ep = s.seasons[i].episodes[j]; seasonEps = s.seasons[i].episodes }
            page.addRow(0, page.ep ? (page.ep.seasonNumber === 0 ? "Specials" : "Season " + page.ep.seasonNumber) : "Episodes", seasonEps.map(function (e) {
                return { kind: "episode", ep: e, title: "E" + e.episodeNumber + " · " + (e.title || "Episode " + e.episodeNumber), still: e.still, fanart: e.still,
                         sub: (e.id === page.target.id ? "▶ watching" : (app.watched("episode", e.id) ? "✓ watched" : (e.hasFile ? "on the server" : "not on the server"))) }
            }), true)
            if (s.tmdbId) {
                app.get("/api/meta/tv/" + s.tmdbId, function (m) {
                    page.meta = m
                    var lead = (m.crew || []).filter(function (c) { return c.role === "Creator" || c.role === "Director" })
                    page.addRow(1, "Cast & crew", lead.concat(m.cast || []).slice(0, 30).map(function (c) { return { kind: "person", id: c.id, title: c.name, photo: c.photo, sub: c.role } }), false)
                }, function () {})
                app.get("/api/similar/tv/" + s.tmdbId, function (r) { page.addRow(2, "More like this", (r.items || []).map(function (x) { return Object.assign({ kind: "title", sub: x.year ? String(x.year) : "" }, x) }), false) }, function () {})
            }
        }, function () {})
    }
    function addRow(slot, title, items, wide) {
        if (!items || !items.length) return
        var r = rows.slice(); r.push({ slot: slot, title: title, items: items, wide: wide })
        r.sort(function (a, b) { return a.slot - b.slot })
        var keep = -1
        for (var i = 0; i < more.count; i++) if (more.itemAt(i) && more.itemAt(i).activeFocus) keep = rows[i].slot
        rows = r
        if (keep >= 0) Qt.callLater(function () { for (var k = 0; k < rows.length; k++) if (rows[k].slot === keep) more.itemAt(k).forceActiveFocus() })
        if (slot === 0) Qt.callLater(function () {          // the season row starts on this episode
            var l = more.itemAt(0) ? more.itemAt(0).findList() : null
            if (l) for (var k = 0; k < items.length; k++) if (items[k].ep && items[k].ep.id === page.target.id) { l.currentIndex = k; l.positionViewAtIndex(k, ListView.Center) }
        })
    }
    function facts() {
        var m = meta || {}, s0 = series || {}, e = ep || {}
        return [["Episode aired", e.airDate || ""], ["Series", [s0.year || "", s0.network || ""].filter(function (x) { return x !== "" }).join(" · ")],
                ["Seasons", m.seasons ? String(m.seasons) : ""], ["Status", m.status || ""], ["Next episode", m.nextEpisode || ""],
                ["Studio", (m.studios || []).join(", ")], ["IMDb", m.imdbId || s0.imdbId || ""]].filter(function (f) { return f[1] !== "" })
    }
    function extra() { return { year: ep && ep.airDate ? String(ep.airDate).slice(0, 4) : (series && series.year ? String(series.year) : ""), overview: ep ? ep.overview || "" : "" } }
    function open(it) {
        if (it.kind === "episode") {
            if (it.ep.id === target.id) { buttons.focusFirst(); return }
            var p = app.progressOf("episode", it.ep.id)
            app.push("EpisodeInfoPage.qml", { entry: { positionMs: p ? p.positionMs : 0, durationMs: p ? p.durationMs : 0,
                target: { kind: "episode", id: it.ep.id, title: (series ? series.title : "") + " · S" + it.ep.seasonNumber + "E" + it.ep.episodeNumber,
                          poster: series ? series.poster : target.poster, parentTvdbId: target.parentTvdbId } } })
        } else if (it.kind === "person") app.push("PersonPage.qml", { personId: it.id })
        else app.openItem(it)
    }
    function step(from, dir) {
        var i = from + dir
        if (i < 0) { buttons.focusFirst(); return }
        if (i < rows.length) more.itemAt(i).forceActiveFocus()
    }

    // ---------------------------------------------------------------- look
    Image {
        anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; opacity: 0.4
        source: page.ep && page.ep.still ? api.asset(page.ep.still) : (page.series && page.series.fanart ? api.asset(page.series.fanart) : ""); sourceSize.width: 1280
    }
    Rectangle { anchors.fill: parent; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#FA060C1C" } GradientStop { position: 0.65; color: "#C8060C1C" } GradientStop { position: 1; color: "#60060C1C" } } }
    Rectangle { anchors.fill: parent; gradient: Gradient { GradientStop { position: 0.45; color: "#00060C1C" } GradientStop { position: 1; color: "#F0060C1C" } } }
    Flickable {
        id: scroller
        anchors.fill: parent
        contentHeight: body.height + 260
        interactive: false
        Behavior on contentY { NumberAnimation { duration: 200 } }
        function toEnd() { contentY = Math.max(0, contentHeight - height) }
        function show(item) {
            var y = item.mapToItem(body, 0, 0).y
            if (y + item.height + 60 > contentY + height) contentY = Math.min(contentHeight - height, y + item.height + 60 - height)
            if (y - 60 < contentY) contentY = Math.max(0, y - 60)
        }
        Column {
            id: body
            y: 90; width: 1920; spacing: 26
            Item {                                   // the header: at least as tall as the poster on the right
                width: 1920; height: Math.max(head.height, 520)
            Column {
                id: head
                x: Theme.edge; width: 1300; spacing: 20
                Text { text: page.series ? page.series.title : (page.target.title || ""); color: Theme.textBody; font.pixelSize: 36; font.weight: Font.DemiBold }
                Text {
                    width: parent.width; wrapMode: Text.Wrap; color: Theme.textHi; font.pixelSize: 64; font.weight: Font.Bold
                    text: page.ep ? "S" + page.ep.seasonNumber + " · E" + page.ep.episodeNumber + "   " + (page.ep.title || "") : (page.target.title || "")
                }
                Text {
                    color: Theme.gold; font.pixelSize: 26
                    text: [page.ep && page.ep.airDate ? page.ep.airDate : "", page.series && page.series.network ? page.series.network : "",
                           page.meta ? (page.meta.genres || []).slice(0, 3).join(" · ") : "", page.meta && page.meta.tmdbRating ? "★ " + Number(page.meta.tmdbRating).toFixed(1) : ""]
                          .filter(function (x) { return x !== "" }).join("   ")
                }
                RatingsRow { meta: page.meta }
                Text { width: parent.width; visible: text !== ""; text: page.ep ? page.ep.overview || "" : ""; color: Theme.textBody; font.pixelSize: 28; wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight }
                Item {
                    visible: page.resumeAt > 0 && (page.entry.durationMs || 0) > 0
                    width: 700; height: 26
                    Rectangle { width: parent.width; height: 8; radius: 4; color: Theme.navy700; anchors.verticalCenter: parent.verticalCenter
                        Rectangle { height: parent.height; radius: 4; color: Theme.accent; width: parent.width * Math.min(1, (page.entry.positionMs || 0) / Math.max(1, page.entry.durationMs || 1)) } }
                }
                BtnRow {
                    id: buttons
                    Btn { text: page.resumeAt > 0 ? "▶  Resume " + Theme.time(page.resumeAt) : "▶  Play"; primary: true
                          onClicked: app.play(page.target, page.resumeAt, page.extra()) }
                    Btn { text: "Play from start"; visible: page.resumeAt > 0; onClicked: app.play(page.target, 0, page.extra()) }
                    Btn { text: "Subtitles"; onClicked: app.push("SubtitlesPage.qml", { target: page.target }) }
                    Btn { text: "All episodes"; visible: !!page.target.parentTvdbId
                          onClicked: app.push("DetailsPage.qml", { kind: "series", tvdbId: page.target.parentTvdbId, tmdbId: page.series ? page.series.tmdbId || 0 : 0,
                                                                   season: page.ep ? page.ep.seasonNumber : -1, openAtEpisode: page.target.id }) }
                    Keys.onDownPressed: page.step(-1, 1)
                    onActiveFocusChanged: if (activeFocus) scroller.contentY = 0
                }
            }
            }
            Repeater {
                id: more
                model: page.rows
                delegate: MediaRow {
                    id: mr
                    function findList() { for (var i = 0; i < children.length; i++) if (children[i].objectName === "rowList") return children[i]; return null }
                    title: modelData.title; items: modelData.items; wide: modelData.wide
                    captionOf: function (it) { return it.sub || "" }
                    onActivated: (item) => page.open(item)
                    Keys.onUpPressed: page.step(index, -1)
                    Keys.onDownPressed: page.step(index, 1)
                    onActiveFocusChanged: if (activeFocus) { if (index === page.rows.length - 1) scroller.toEnd(); else scroller.show(mr) }
                }
            }
            // the series' details at the bottom (and room under them)
            Column {
                x: Theme.edge; spacing: 8
                visible: page.facts().length > 0
                Text { text: "Details"; color: Theme.textBody; font.pixelSize: 32; font.weight: Font.DemiBold }
                Repeater {
                    model: page.facts()
                    Row {
                        spacing: 20
                        Text { width: 260; text: modelData[0]; color: Theme.muted; font.pixelSize: 24 }
                        Text { width: 1300; text: modelData[1]; color: Theme.textBody; font.pixelSize: 24; wrapMode: Text.Wrap }
                    }
                }
                Item { objectName: "detailsEnd"; width: 1; height: 1 }      // the last line's end (tests)
            }
        }
    }
    Image {
        visible: !!(page.series && page.series.poster)
        x: 1920 - Theme.edge - 320; y: 100; width: 320; height: 480; fillMode: Image.PreserveAspectCrop; asynchronous: true
        source: page.series && page.series.poster ? api.asset(page.series.poster) : ""; sourceSize.width: 400
        opacity: scroller.contentY < 100 ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
    }
    // buttons focused (coming back up too): the top in view
    Connections {
        target: page.Window.window
        function onActiveFocusItemChanged() { for (var it = page.Window.activeFocusItem; it; it = it.parent) if (it === buttons) { scroller.contentY = 0; return } }
    }
}
