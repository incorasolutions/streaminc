import QtQuick

// Four digits (the remote's number keys work too).
FocusScope {
    id: pad
    property string title: "Enter the PIN"
    property string error: ""
    signal entered(string pin)
    signal cancelled()
    property string pin: ""
    width: 520; height: col.height
    function reset() { pin = ""; kb.text = "" }
    Column {
        id: col
        spacing: 24
        anchors.horizontalCenter: parent.horizontalCenter
        Text { text: pad.title; color: Theme.textHi; font.pixelSize: 40; font.weight: Font.Bold; anchors.horizontalCenter: parent.horizontalCenter }
        Row {
            spacing: 22; anchors.horizontalCenter: parent.horizontalCenter
            Repeater {
                model: 4
                Rectangle { width: 34; height: 34; radius: 17; color: index < kb.text.length ? Theme.accent : Theme.navy700 }
            }
        }
        Text { text: pad.error; visible: pad.error !== ""; color: Theme.softRed; font.pixelSize: 26; anchors.horizontalCenter: parent.horizontalCenter }
        Keyboard {
            id: kb; numbers: true; focus: true; doneText: "OK"
            anchors.horizontalCenter: parent.horizontalCenter
            onTextChanged: { if (text.length > 4) text = text.slice(0, 4); if (text.length === 4) { var p = text; text = ""; pad.entered(p) } }
            onDone: if (text.length === 4) pad.entered(text)
        }
    }
    Keys.onPressed: (e) => { if (Theme.isBack(e.key) && e.key !== Qt.Key_Backspace) { pad.cancelled(); e.accepted = true } }
}
