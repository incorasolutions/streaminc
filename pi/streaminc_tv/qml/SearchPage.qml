import QtQuick

// Search with the on-screen keyboard: results come in while you type.
FocusScope {
    id: page
    property var results: null
    property string shown: ""
    readonly property int kbAt: kb.current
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
            onExitRight: if (rows.count) rows.forceActiveFocus()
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
            onActivated: (item) => { if (modelData.people) app.push("PersonPage.qml", { personId: item.id }); else app.openItem(item) }
        }
        Keys.onLeftPressed: kb.forceActiveFocus()
        Keys.onUpPressed: (e) => { if (currentIndex > 0) currentIndex--; else top.focusIt() }
    }
    Text {
        visible: page.results !== null && rows.count === 0
        x: 900; y: 200; text: "Nothing found for “" + page.shown + "”"; color: Theme.muted; font.pixelSize: 30
    }
}
