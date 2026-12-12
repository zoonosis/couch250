"""Help page: mode summaries and controller reference."""

from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .components import PageHeader

HELP_TEXT = """
<h2>What this app does</h2>
<p>It switches the memory layout of the BC-250 between memory profiles:
the UMA carve-out, the TTM GTT window, zram or zswap, an optional disk
swapfile and the memory related sysctls. Three profiles are built in
(Gaming / desktop, Switch 2 / Lichii and PS5 / Kyty); custom profiles can be
created in the app or imported from a file. Every switch is backed up first
and can be undone from the Health page.</p>
<p>The Launch page starts the launchers installed on this board and provides
Exit and Shutdown cards. Missing launchers stay visible as <b>NOT
INSTALLED</b> unless you hide them in Settings.</p>

<h2>Launch page</h2>
<p>The Share+Options chord opens this app directly on the Launch page once
the chord has been adopted (<code>couch250-ctl adopt-chord</code>). Use
the card button to open a launcher or close it again; a running launcher
shows a <b>RUNNING</b> badge. Cards can be hidden or reordered in Settings.</p>
<p><b>Kyty (PS5)</b> does not start directly: its card opens the "Choose a
PS5 game" picker, a cover-flow row of the games found in the PS5 games
folder (set in Settings, <code>~/Games/PS5</code> by default). Left / right
moves between covers, <b>Cross</b> plays the focused game in a fullscreen
session, <b>Square</b> edits that game's Kyty options (upscaler, frame
generation, present mode, vblank, audio, DualSense volumes and extra
environment) and <b>Circle</b> goes back. With a mouse or keyboard the
<b>Play</b> and <b>Settings</b> buttons act on the selected cover. The picker
only starts a session; stop the game from the game itself.</p>
<p><b>Exit</b> closes this app. <b>Shutdown</b> powers off the board after a
confirmation. Circle stays on the Launch page, so quitting is always deliberate.</p>

<h2>Profiles</h2>
<p><b>Gaming / desktop</b> &mdash; 8 GB UMA, zram as large as RAM, swappiness
150 and proactive compaction off. Use this for games and normal desktop
work.</p>
<p><b>Switch 2 / Lichii</b> &mdash; 512 MB UMA with a 12 GiB GTT window so the
emulator guest keeps its memory, zram at 75% of RAM (capped at 16 GiB) and
swappiness 10 so the guest is not evicted.</p>
<p><b>PS5 / Kyty</b> &mdash; 512 MB UMA with a 14 GiB GTT window plus the
scheduler parameters the native PS5 emulator expects. zram is disabled and
zswap (zstd, 25% pool) compresses swap pages with the shrinker off. The
profile creates and enables a 16 GiB disk swapfile
(<code>/swap/swapfile</code>) and keeps its fstab entry; switching to a
profile without disk swap turns it off and removes that entry.</p>
<p>Applying a profile asks for authentication when polkit requires it,
shows what will change and warns about launchers that are running. You can
apply without restarting, apply and restart, or force it while an app runs.
A change may need a restart to take effect; the Status page shows whether
one is pending.</p>

<h2>Other pages</h2>
<p><b>Status</b> &mdash; the live memory layout: active and pending profile,
UMA carve-out, video memory, GTT, TTM limits, zram / zswap / disk swap and
the tuning values.</p>
<p><b>Health</b> &mdash; checks for conflicting settings and leftovers from
older memory layouts, with a Re-apply or reinstall action per finding, plus
<b>Restore last backup</b> and <b>Restart now</b>.</p>
<p><b>Settings</b> &mdash; appearance (follow the desktop, dark or light),
fullscreen, the controller hint bar, auto refresh, the Launch page card
layout, importing and exporting custom profiles, restoring the recommended
settings (the gaming profile) and the PS5 games folder.</p>

<h2>Important reminder</h2>
<p>Switch to the right memory profile before starting a heavy game or emulator.
A running game is a good reason to defer a profile switch until it is finished.
The Launch page can close the launcher itself, but it does not save or close
the game running inside it.</p>

<h2>Controller map</h2>
<p>D-pad or left stick &mdash; move the selection<br>
Cross &mdash; activate the selected item (play the selected game in the picker)<br>
Circle &mdash; go back or leave edit mode<br>
Square &mdash; edit the selected game's settings in the picker<br>
Triangle &mdash; create a new custom profile<br>
L1 / R1 &mdash; previous or next page<br>
Share+Options &mdash; open the Launch page</p>
<p>The bar at the bottom shows whether a DualSense is connected and its
battery level.</p>

<h2>Memory pressure warnings</h2>
<p>With a small UMA carve-out the graphics memory comes from system RAM, so a
game that asks for more video memory than the profile provides will run out
of memory or crash. If the system starts to swap heavily or the desktop feels
sluggish, switch back to the gaming profile and restart.</p>
"""


class HelpPage(QWidget):
    """Static help text."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(self.scroll)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        layout.addWidget(PageHeader("Help", "What each profile does and how the controller maps onto the app."))
        text = QLabel(HELP_TEXT)
        text.setWordWrap(True)
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        layout.addWidget(text)
        layout.addStretch(1)
        self.scroll.setWidget(container)

    def scroll_by(self, delta_y: int) -> None:
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.value() + int(delta_y))

    def focus_groups(self) -> List[List[QWidget]]:
        return []
