import QtQuick

// A square cover (album, playlist) or a round picture (artist) with two lines under it.
Item {
    id: tile
    property var item
    property bool focused: false
    width: 250; height: 250 + 70
    z: focused ? 2 : 1
    Rectangle {
        id: frame
        width: 250; height: 250
        radius: 14
        color: Theme.navy800
        clip: true
        scale: tile.focused ? 1.08 : 1
        Behavior on scale { NumberAnimation { duration: 130 } }
        border.width: tile.focused ? 4 : 0
        border.color: Theme.textHi
        Text {
            anchors.centerIn: parent; visible: img.status !== Image.Ready
            text: tile.item && tile.item.round ? (tile.item.title || "?").charAt(0) : "♪"; color: Theme.muted; font.pixelSize: 80
        }
        Image {
            id: img
            anchors.fill: parent; anchors.margins: tile.focused ? 4 : 0
            fillMode: Image.PreserveAspectCrop; asynchronous: true; cache: true
            sourceSize.width: 300
            source: tile.item && tile.item.cover ? api.asset(tile.item.cover) : ""
        }
    }
    Column {
        y: 262; width: parent.width; spacing: 2
        Text { width: parent.width; text: tile.item ? tile.item.title || "" : ""; color: tile.focused ? Theme.textHi : Theme.textBody
               font.pixelSize: 24; font.weight: Font.DemiBold; elide: Text.ElideRight
               horizontalAlignment: tile.item && tile.item.round ? Text.AlignHCenter : Text.AlignLeft }
        Text { width: parent.width; text: tile.item ? tile.item.subtitle || "" : ""; color: Theme.muted; font.pixelSize: 20; elide: Text.ElideRight
               horizontalAlignment: tile.item && tile.item.round ? Text.AlignHCenter : Text.AlignLeft }
    }
}
