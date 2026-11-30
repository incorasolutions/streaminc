import QtQuick

// A music row: a title and covers going right. items: [{cover, title, subtitle, round, …}]; OK -> activated(item, index).
FocusScope {
    id: row
    property string title
    property var items: []
    signal activated(var item, int index)
    width: parent ? parent.width : 1800
    height: titleText.height + 18 + 320 + 40
    Text {
        id: titleText
        x: Theme.edge
        text: row.title; color: row.activeFocus ? Theme.textHi : Theme.textBody
        font.pixelSize: 32; font.weight: Font.DemiBold
    }
    ListView {
        id: list
        focus: true
        anchors { top: titleText.bottom; topMargin: 18; left: parent.left; right: parent.right; bottom: parent.bottom }
        orientation: ListView.Horizontal
        spacing: 30
        leftMargin: Theme.edge; rightMargin: Theme.edge
        model: row.items
        highlightMoveDuration: 180
        preferredHighlightBegin: Theme.edge; preferredHighlightEnd: width - Theme.edge - 260
        highlightRangeMode: ListView.ApplyRange
        delegate: MusicTile {
            item: modelData
            focused: ListView.isCurrentItem && list.activeFocus
            MouseArea { anchors.fill: parent; onClicked: { list.currentIndex = index; list.forceActiveFocus(); row.activated(modelData, index) } }
        }
        Keys.onPressed: (e) => { if (Theme.isOk(e.key) && currentIndex >= 0) { row.activated(row.items[currentIndex], currentIndex); e.accepted = true } }
    }
}
