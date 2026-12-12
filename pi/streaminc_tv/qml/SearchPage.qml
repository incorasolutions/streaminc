import QtQuick

// Search with the on-screen keyboard: results come in while you type.
FocusScope {
    id: page
    property var results: null
    property string shown: ""
    readonly property int kbAt: kb.current
    // v2.0: your recent searches (on this box), shown while the box is empty; OK searches again
    property var recent: { try { return JSON.parse(api.setting("recentSearches") || "[]") } catch (e) { return [] } }
    function keep(q) {
        if (!app.on("srecent") || !q) return
        var l = [q].concat(recent.filter(function (x) { return x.toLowerCase() !== q.toLowerCase() })).slice(0, 8)
        recent = l; api.setSetting("recentSearches", JSON.stringify(l))
    }
    Timer { id: debounce; interval: 600; onTriggered: page.search() }
    function search() {
        var q = kb.text.trim()
        if (q.length < 2) { results = null; return }
        app.get("/api/search?q=" + encodeURIComponent(q), function (d) { if (kb.text.trim() === q) { results = d; shown = q } })
    }
    TopBar { id: top; current: "search"; Keys.onDownPressed: kb.forceActiveFocus() }
    Column {
        x: Theme.edge; y: 150; spacing: 24
        Rectangle {
            width: kb.width; height: 84; radius: 16; color: Theme.navy850; border.color: Theme.navy600
            Text { x: 24; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 48; elide: Text.ElideLeft
                   text: kb.text === "" ? "Movies, series, people…" : kb.text + "▏"; color: kb.text === "" ? Theme.muted : Theme.textHi; font.pixelSize: 32 }
        }
        Keyboard {
            id: kb; focus: true; doneText: "Search"
            onTextChanged: debounce.restart()
            onDone: { page.search(); if (rows.count) rows.forceActiveFocus() }
            onExitRight: { if (rows.count) rows.forceActiveFocus(); else if (recentList.visible) recentList.forceActiveFocus() }
            onExitUp: top.focusIt()
        }
    }
    ListView {
        id: rows
        footer: Item { width: 1; height: 260 }     // room under the last row: it shows whole
        x: 870; y: 150; width: 1920 - 870; height: 1080 - 150
        clip: true; spacing: 10
        highlightRangeMode: ListView.StrictlyEnforceRange; preferredHighlightBegin: 0; preferredHighlightEnd: 100
        model: {
            var r = page.results; if (!r) return []
            var out = []
            if (r.movies && r.movies.length) out.push({ title: "Movies", items: r.movies })
            if (r.series && r.series.length) out.push({ title: "Series", items: r.series })
            if (r.people && r.people.length) out.push({ title: "People", items: r.people, people: true })
            return out
        }
        delegate: MediaRow {
            width: rows.width
            title: modelData.title; items: modelData.items; focus: ListView.isCurrentItem
            captionOf: modelData.people ? function (it) { return it.department || it.knownForDepartment || "" } : null
            onActivated: (item) => { page.keep(page.shown); if (modelData.people) app.push("PersonPage.qml", { personId: item.id }); else app.openItem(item) }
        }
        Keys.onLeftPressed: kb.forceActiveFocus()
        Keys.onUpPressed: (e) => { if (currentIndex > 0) currentIndex--; else top.focusIt() }
    }
    Text {
        visible: page.results !== null && rows.count === 0
        x: 900; y: 200; text: "Nothing found for “" + page.shown + "”"; color: Theme.muted; font.pixelSize: 30
    }
    Column {
        x: 900; y: 160; spacing: 14
        visible: app.on("srecent") && page.results === null && kb.text === "" && page.recent.length > 0
        Text { text: "Recent searches"; color: Theme.textBody; font.pixelSize: 30; font.weight: Font.DemiBold }
        ListView {
            id: recentList
            objectName: "recentSearches"
            visible: parent.visible
            width: 800; height: count * 66; spacing: 8; interactive: false
            model: page.recent
            delegate: Rectangle {
                property bool on: ListView.isCurrentItem && recentList.activeFocus
                width: 800; height: 58; radius: 29; color: on ? Theme.textHi : Theme.navy850
                Text { x: 28; anchors.verticalCenter: parent.verticalCenter; text: "↺  " + modelData; color: parent.on ? Theme.navy950 : Theme.textBody; font.pixelSize: 26 }
            }
            Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { kb.text = model[currentIndex]; page.search(); kb.forceActiveFocus(); e.accepted = true } }
            Keys.onLeftPressed: kb.forceActiveFocus()
        }
    }
}
