import QtQuick

// "stream" in white, "inc" in blue: the same on every device.
Row {
    property int size: 40
    Text { text: "stream"; color: Theme.textHi; font.pixelSize: parent.size; font.weight: Font.Bold }
    Text { text: "inc"; color: Theme.accent; font.pixelSize: parent.size; font.weight: Font.Bold }
}
