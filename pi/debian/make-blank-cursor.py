#!/usr/bin/env python3
"""Writes an invisible mouse-pointer theme (Xcursor format, 1×1 fully transparent) for the TV box:
make-blank-cursor.py <theme folder>. The display server (cage) uses it, so no pointer shows on the TV."""
import os
import struct
import sys

IMAGE = 0xFFFD0002
NAMES = ["default", "left_ptr", "arrow", "top_left_arrow", "pointer", "hand1", "hand2", "text", "xterm", "ibeam",
         "wait", "watch", "progress", "left_ptr_watch", "grab", "grabbing", "fleur", "move", "crosshair", "cross",
         "not-allowed", "help", "question_arrow", "context-menu", "all-scroll", "col-resize", "row-resize"]


def blank() -> bytes:
    size = 24
    header = struct.pack("<4sIII", b"Xcur", 16, 0x10000, 1)
    toc = struct.pack("<III", IMAGE, size, 16 + 12)
    image = struct.pack("<IIIIIIIII", 36, IMAGE, size, 1, 1, 1, 0, 0, 0) + struct.pack("<I", 0)   # 1×1, transparent
    return header + toc + image


def main(theme: str) -> None:
    cursors = os.path.join(theme, "cursors")
    os.makedirs(cursors, exist_ok=True)
    with open(os.path.join(theme, "index.theme"), "w") as f:
        f.write("[Icon Theme]\nName=streaminc-blank\nComment=No mouse pointer on the TV\n")
    data = blank()
    for name in NAMES:
        with open(os.path.join(cursors, name), "wb") as f:
            f.write(data)


if __name__ == "__main__":
    main(sys.argv[1])
