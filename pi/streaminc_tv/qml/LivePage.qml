import QtQuick

// Live TV: the channels with what's on now and next (Tvheadend through the bridge).
FocusScope {
    id: page
    property var all: []
    property bool loading: true
    // v2.0: channel groups (Tvheadend's channel tags): zapping stays inside the group you picked
    property string group: api.setting("liveGroup") || ""
    readonly property var groups: { var g = []; all.forEach(function (c) { (c.groups || []).forEach(function (x) { if (g.indexOf(x) < 0) g.push(x) }) }); return g }
    readonly property var channels: !app.on("lcat") || group === "" ? all : all.filter(function (c) { return (c.groups || []).indexOf(group) >= 0 })
    readonly property var kindColors: ({ film: "#E6735A", news: "#5AC8E6", sport: "#5AC08C", kids: "#E6B85A", music: "#B45AE6", docs: "#8DB4FF", show: "#E65A9B", arts: "#C6D0E6" })
    function pickGroup(g) { group = g; api.setSetting("liveGroup", g); list.currentIndex = 0 }
    function load() {
        app.get("/api/live/channels", function (d) {
            loading = false; all = d.channels || []
            if (page.group && page.groups.indexOf(page.group) < 0) page.group = ""
            var last = api.setting("liveChannel")
            for (var i = 0; i < channels.length; i++) if (channels[i].id === last) { list.currentIndex = i; break }
        }, function (m) { loading = false; app.toast(m) })
    }
    Component.onCompleted: { load(); top.focusIt() }     // the top bar keeps the remote; ↓ the channels
    Timer { interval: 60000; repeat: true; running: true; onTriggered: page.load() }
    TopBar { id: top; current: "live"; Keys.onDownPressed: (groupRow.visible ? groupRow : list).forceActiveFocus() }
    ListView {
        id: groupRow
        objectName: "liveGroups"
        visible: app.on("lcat") && page.groups.length > 0
        anchors { left: parent.left; right: parent.right; top: top.bottom; topMargin: 6 }
        leftMargin: Theme.edge; height: visible ? 64 : 0
        orientation: ListView.Horizontal; spacing: 14
        model: [""].concat(page.groups)
        delegate: Rectangle {
            property bool on: ListView.isCurrentItem && groupRow.activeFocus
            width: gl.implicitWidth + 44; height: 56; radius: 28
            color: on ? Theme.textHi : (modelData === page.group ? Theme.accentDeep : Theme.navy800)
            Text { id: gl; anchors.centerIn: parent; text: modelData === "" ? "All channels" : modelData; color: parent.on ? Theme.navy950 : Theme.textHi; font.pixelSize: 26 }
        }
        Keys.onPressed: (e) => { if (Theme.isOk(e.key)) { page.pickGroup(model[currentIndex]); list.forceActiveFocus(); e.accepted = true } }
        Keys.onUpPressed: top.focusIt()
        Keys.onDownPressed: list.forceActiveFocus()
        onActiveFocusChanged: if (activeFocus) currentIndex = Math.max(0, model.indexOf(page.group))
    }
    Text { visible: list.activeFocus && app.on("lmore"); anchors { right: parent.right; rightMargin: Theme.edge; top: parent.top; topMargin: 126 }
           text: "→ or ☰  Programme · Record"; color: Theme.muted; font.pixelSize: 22 }
    Text { visible: !page.loading && page.channels.length === 0; anchors.centerIn: parent; text: "No channels on Tvheadend."; color: Theme.muted; font.pixelSize: 30 }
    ListView {
        id: list
        anchors { left: parent.left; right: parent.right; top: groupRow.visible ? groupRow.bottom : top.bottom; topMargin: 20; bottom: parent.bottom }
        leftMargin: Theme.edge; rightMargin: Theme.edge
        clip: true; spacing: 8
        model: page.channels
        highlightMoveDuration: 120
        preferredHighlightBegin: 200; preferredHighlightEnd: 700; highlightRangeMode: ListView.ApplyRange
        delegate: Rectangle {
            property bool on: ListView.isCurrentItem && list.activeFocus
            width: list.width - 2 * Theme.edge; height: 120; radius: 14
            color: on ? Theme.navy700 : Theme.navy850
            border.width: on ? 3 : 0; border.color: Theme.textHi
            Rectangle {
                id: logo; x: 16; y: 12; width: 136; height: 96; radius: 10; color: Theme.navy800
                Text { anchors.centerIn: parent; text: modelData.number || ""; color: Theme.muted; font.pixelSize: 26 }
                Image { anchors.fill: parent; anchors.margins: 8; fillMode: Image.PreserveAspectFit; asynchronous: true; source: modelData.logo ? api.asset(modelData.logo) : "" }
            }
            Column {
                anchors { left: logo.right; leftMargin: 26; right: parent.right; rightMargin: 26; verticalCenter: parent.verticalCenter }
                spacing: 6
                Text { text: (modelData.number ? modelData.number + "  " : "") + modelData.name; color: Theme.textHi; font.pixelSize: 30; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                Row {
                    visible: !!modelData.now; spacing: 12; width: parent.width
                    Rectangle { visible: app.on("lgenre") && !!(modelData.now && page.kindColors[modelData.now.kind]); width: 8; height: 26; radius: 4; anchors.verticalCenter: parent.verticalCenter
                                color: modelData.now && page.kindColors[modelData.now.kind] ? page.kindColors[modelData.now.kind] : "transparent" }
                    Text { text: modelData.now ? Theme.clock(modelData.now.start) + "  " + modelData.now.title + (modelData.now.dvr ? "   ● REC" : "") : ""; color: Theme.textBody; font.pixelSize: 24; elide: Text.ElideRight; width: parent.width - 30 }
                }
                Text { visible: !!modelData.next; text: modelData.next ? Theme.clock(modelData.next.start) + "  " + modelData.next.title : ""; color: Theme.muted; font.pixelSize: 22; elide: Text.ElideRight; width: parent.width }
            }
        }
        Keys.onPressed: (e) => {
            if (Theme.isOk(e.key)) { app.push("LivePlayerPage.qml", { channels: page.channels, index: currentIndex }); e.accepted = true }
            else if ((Theme.isMenu(e.key) || e.key === Qt.Key_Right) && app.on("lmore") && currentIndex >= 0) { card.open(page.channels[currentIndex]); e.accepted = true }
        }
        Keys.onUpPressed: (e) => { if (currentIndex <= 0) (groupRow.visible ? groupRow : top).forceActiveFocus(); else currentIndex-- }
    }

    // the programme card: watch, or record it to your server (once, or every time it's on)
    FocusScope {
        id: card
        objectName: "liveCard"
        visible: false; z: 20
        anchors.centerIn: parent; width: 1000; height: ccol.height + 80
        property var ch: null
        readonly property var ev: ch ? ch.now : null
        readonly property var nx: ch ? ch.next : null
        readonly property bool canRec: app.on("lrec") && !(api && api.profileKids)
        function open(c) { ch = c; visible = true; cWatch.forceActiveFocus() }
        function close() { visible = false; list.forceActiveFocus() }
        function rec(e, every) {
            close()
            app.send("POST", "/api/live/record", { eventId: e.id, every: every }, function () {
                app.toast("● " + (every ? "Recording every time: " : "Recording: ") + e.title + ". It lands on your server"); page.load() }, function (m) { app.toast(m) })
        }
        Rectangle { anchors.fill: parent; radius: 24; color: Theme.navy800; border.color: Theme.navy600 }
        Column {
            id: ccol; anchors.centerIn: parent; spacing: 16; width: 880
            Text { text: card.ch ? card.ch.name : ""; color: Theme.muted; font.pixelSize: 26 }
            Text { text: card.ev ? card.ev.title : "Nothing in the guide"; color: Theme.textHi; font.pixelSize: 38; font.weight: Font.Bold; width: parent.width; elide: Text.ElideRight }
            Text { visible: !!card.ev; text: card.ev ? Theme.clock(card.ev.start) + " – " + Theme.clock(card.ev.stop) + (card.ev.kind ? "   ·   " + card.ev.kind : "") : ""; color: Theme.gold; font.pixelSize: 24 }
            Text { visible: !!(card.ev && card.ev.description); text: card.ev ? card.ev.description || "" : ""; color: Theme.textBody; font.pixelSize: 24; width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight }
            Btn { id: cWatch; width: parent.width; text: "▶  Watch"; primary: true
                  onClicked: { card.close(); app.push("LivePlayerPage.qml", { channels: page.channels, index: list.currentIndex }) } }
            Btn { id: cRec; width: parent.width; visible: card.canRec && !!(card.ev && card.ev.id); text: card.ev && card.ev.dvr ? "■  Stop recording" : "●  Record this"
                  onClicked: {
                      if (card.ev.dvr) { var id = card.ev.dvr.id; card.close(); app.send("POST", "/api/live/record", { cancel: id }, function () { app.toast("Stopped"); page.load() }, function (m) { app.toast(m) }) }
                      else card.rec(card.ev, false)
                  } }
            Btn { id: cEvery; width: parent.width; visible: card.canRec && !!(card.ev && card.ev.id && card.ev.series); text: "●●  Record every time it's on"; onClicked: card.rec(card.ev, true) }
            Btn { id: cNext; width: parent.width; visible: card.canRec && !!(card.nx && card.nx.id); text: card.nx ? "●  Record next: " + Theme.clock(card.nx.start) + "  " + card.nx.title : ""; onClicked: card.rec(card.nx, false) }
        }
        function step(d) {        // ↑/↓ through the buttons that show
            var b = [cWatch, cRec, cEvery, cNext].filter(function (x) { return x.visible }), i = 0
            for (var k = 0; k < b.length; k++) if (b[k].activeFocus) i = k
            b[Math.max(0, Math.min(b.length - 1, i + d))].forceActiveFocus()
        }
        Keys.onUpPressed: step(-1)
        Keys.onDownPressed: step(1)
        Keys.onPressed: (e) => { if (Theme.isBack(e.key) || Theme.isMenu(e.key)) { card.close(); e.accepted = true } }
    }
}
