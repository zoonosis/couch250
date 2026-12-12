#!/usr/bin/env python3
"""Regenerate the packaged hicolor icon set from the in-app brand mark."""

from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE_ROOT = os.path.dirname(HERE)
if PACKAGE_ROOT not in sys.path:
    sys.path.insert(0, PACKAGE_ROOT)

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication

from app.ui.widgets import brand_pixmap

SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)


def main() -> int:
    app = QGuiApplication(sys.argv)
    assets = os.path.join(PACKAGE_ROOT, "assets")
    for size in SIZES:
        pixmap = brand_pixmap(size)
        pixmap.setDevicePixelRatio(1.0)
        image = pixmap.toImage().scaled(
            size,
            size,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        path = os.path.join(assets, "couch250-%d.png" % size)
        if not image.save(path):
            print("failed to write %s" % path, file=sys.stderr)
            return 1
        print("wrote %s" % path)
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
