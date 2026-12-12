"""TV remote keys Qt doesn't know. Over HDMI-CEC the kernel sends e.g. KEY_OK / KEY_SELECT for the OK button; Qt has
no key for them and delivers "unknown key" (the arrows work, OK does nothing). They're recognised here by their
Linux key code and turned into ordinary keys, whether or not the streaminc CEC keymap was loaded."""
from __future__ import annotations

from PySide6.QtCore import Property, QCoreApplication, QEvent, QObject, Qt, Signal, Slot
from PySide6.QtGui import QKeyEvent

# Linux input key codes (linux/input-event-codes.h) → the key streaminc understands.
LINUX_KEYS = {
    352: Qt.Key_Return,      # KEY_OK (CEC "Select")
    353: Qt.Key_Return,      # KEY_SELECT
    96: Qt.Key_Return,       # KEY_KPENTER
    28: Qt.Key_Return,       # KEY_ENTER
    158: Qt.Key_Escape,      # KEY_BACK
    174: Qt.Key_Escape,      # KEY_EXIT
    1: Qt.Key_Escape,        # KEY_ESC
    402: Qt.Key_PageUp,      # KEY_CHANNELUP
    403: Qt.Key_PageDown,    # KEY_CHANNELDOWN
    358: Qt.Key_Menu,        # KEY_INFO
    139: Qt.Key_Menu,        # KEY_MENU
    127: Qt.Key_Menu,        # KEY_COMPOSE
    365: Qt.Key_Menu,        # KEY_EPG
    357: Qt.Key_Menu,        # KEY_OPTION
    141: Qt.Key_Menu,        # KEY_SETUP
    362: Qt.Key_Menu,        # KEY_PROGRAM
    164: Qt.Key_MediaTogglePlayPause,   # KEY_PLAYPAUSE
    200: Qt.Key_MediaTogglePlayPause,   # KEY_PLAYCD
    201: Qt.Key_MediaTogglePlayPause,   # KEY_PAUSECD
    207: Qt.Key_MediaTogglePlayPause,   # KEY_PLAY
    119: Qt.Key_MediaTogglePlayPause,   # KEY_PAUSE
    166: Qt.Key_MediaStop,   # KEY_STOPCD
    128: Qt.Key_MediaStop,   # KEY_STOP
    208: Qt.Key_AudioForward,   # KEY_FASTFORWARD
    168: Qt.Key_AudioRewind,    # KEY_REWIND
    163: Qt.Key_MediaNext,      # KEY_NEXTSONG
    165: Qt.Key_MediaPrevious,  # KEY_PREVIOUSSONG
    407: Qt.Key_MediaNext,      # KEY_NEXT
    412: Qt.Key_MediaPrevious,  # KEY_PREVIOUS
}
for _i, _code in enumerate((512, 513, 514, 515, 516, 517, 518, 519, 520, 521)):   # KEY_NUMERIC_0..9
    LINUX_KEYS[_code] = Qt.Key_0 + _i

_KNOWN = {Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right}


def translate(key: int, scan: int) -> int | None:
    """The key to use instead, or None to leave the event alone. Qt reports the Linux code as is (evdev input) or
    + 8 (libinput / xkb input), so both are tried."""
    if key not in (0, int(Qt.Key_unknown)) and key not in (int(Qt.Key_Select), int(Qt.Key_Back), int(Qt.Key_Exit),
                                                           int(Qt.Key_ChannelUp), int(Qt.Key_ChannelDown), int(Qt.Key_Info), int(Qt.Key_Guide)):
        return None
    for code in (scan - 8, scan):
        if code in LINUX_KEYS:
            return int(LINUX_KEYS[code])
    if key == int(Qt.Key_Select):
        return int(Qt.Key_Return)
    if key in (int(Qt.Key_Back), int(Qt.Key_Exit)):
        return int(Qt.Key_Escape)
    return None


_ARROWS = {int(Qt.Key_Up), int(Qt.Key_Down), int(Qt.Key_Left), int(Qt.Key_Right)}
HOLD, STEP = 0.6, 0.2          # a held arrow repeats after 0.6 s, at most 5 steps a second


class Repeat:
    """Calm key repeat. Over HDMI-CEC the TV's "released" can come late; the system then repeats the key 25 times a
    second and a list or menu runs away. Held arrows step calmly; OK / Back / Menu never repeat."""

    def __init__(self):
        self.down: dict[int, float] = {}
        self.last: dict[int, float] = {}

    def allow(self, key: int, auto: bool, now: float) -> bool:
        if not auto:
            self.down[key] = self.last[key] = now
            return True
        if key not in _ARROWS:
            return False
        first = self.down.setdefault(key, now)
        if now - first < HOLD or now - self.last.get(key, 0) < STEP:
            return False
        self.last[key] = now
        return True


class RemoteKeys(QObject):
    """Also the screensaver's clock: when the remote (or a mouse) was last used. While the screensaver shows, the
    first key only closes it."""
    saverChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repeat = Repeat()
        import time
        self._last = time.monotonic()
        self._saver = False
        self._swallow: int | None = None        # the key that closed the screensaver: its release goes nowhere too
        self.tap = None                          # the soft tap sound on each key (Backend.tap; it checks Control → Sounds)

    @Slot()
    def poke(self):
        import time
        self._last = time.monotonic()

    @Slot(result=float)
    def idleSeconds(self) -> float:
        import time
        return time.monotonic() - self._last

    def _set_saver(self, on: bool):
        if on != self._saver:
            self._saver = on
            self.saverChanged.emit()

    saver = Property(bool, lambda s: s._saver, _set_saver, notify=saverChanged)

    def eventFilter(self, obj, event):
        t = event.type()
        if t in (QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.Wheel):
            self.poke()
            if self._saver:
                self._set_saver(False)
                self._swallow = int(event.key()) if t == QEvent.KeyPress else None
                return t != QEvent.MouseMove
        elif t == QEvent.KeyRelease and self._swallow is not None and int(event.key()) == self._swallow:
            if not event.isAutoRepeat():
                self._swallow = None
            return True
        if t == QEvent.KeyPress and event.isAutoRepeat():
            import time
            key = translate(int(event.key()), int(event.nativeScanCode())) or int(event.key())
            if not self.repeat.allow(key, True, time.monotonic()):
                return True
        elif t == QEvent.KeyPress and not getattr(event, "_streaminc", False):
            import time
            if self.tap:
                self.tap()
            key = translate(int(event.key()), int(event.nativeScanCode())) or int(event.key())
            self.repeat.allow(key, False, time.monotonic())
        if t in (QEvent.KeyPress, QEvent.KeyRelease) and not getattr(event, "_streaminc", False):
            new = translate(int(event.key()), int(event.nativeScanCode()))
            if new is not None and new != int(event.key()):
                text = "\r" if new == int(Qt.Key_Return) else ("\x1b" if new == int(Qt.Key_Escape) else "")
                e = QKeyEvent(t, Qt.Key(new), event.modifiers(), event.nativeScanCode(), event.nativeVirtualKey(),
                              event.nativeModifiers(), text, event.isAutoRepeat(), event.count())
                QCoreApplication.sendEvent(obj, e)
                return True
        return False


def install(app) -> RemoteKeys:
    f = RemoteKeys(app)
    app.installEventFilter(f)
    return f
