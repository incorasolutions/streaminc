import QtQuick

// A text box: OK opens the on-screen keyboard.
Rectangle {
    id: f
    property string label
    property string value
    property bool secret: false
    signal open()
    width: 900; height: 104; radius: 16
    color: activeFocus ? Theme.navy700 : Theme.navy850
    border.width: activeFocus ? 3 : 1; border.color: activeFocus ? Theme.textHi : Theme.navy600
    Text { x: 28; y: 14; text: f.label; color: Theme.muted; font.pixelSize: 22 }
    Text {
        x: 28; y: 46; width: parent.width - 56; elide: Text.ElideRight
        text: f.value === "" ? "—" : (f.secret ? f.value.replace(/./g, "•") : f.value)
        color: Theme.textHi; font.pixelSize: 32
    }
    Keys.onPressed: (e) => { if (Theme.isOk(e.key)) { f.open(); e.accepted = true } }
    MouseArea { anchors.fill: parent; onClicked: { f.forceActiveFocus(); f.open() } }
}
