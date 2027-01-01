"""The small canvas showing where the face cam will sit, or a rendered preview frame."""

from __future__ import annotations

import tkinter as tk

from .model import Corner
from .theme import ACCENT, BG, MUTED, px

PANE_WIDTH = 208
PANE_HEIGHT = 117
INSET = 6
SKETCH_ASPECT = 1.2


class PreviewPane(tk.Canvas):
    def __init__(self, parent) -> None:
        self.size = (px(parent, PANE_WIDTH), px(parent, PANE_HEIGHT))
        super().__init__(parent, width=self.size[0], height=self.size[1], bg=BG, highlightthickness=1, highlightbackground=MUTED)
        self._image: tk.PhotoImage | None = None

    def sketch(self, corner: Corner, percent: int) -> None:
        """Draw a block where the camera goes; a rendered preview stays until replaced."""
        if self._image is not None:
            return
        width, height = self.size
        box_w, box_h = int(width * percent / 100) + INSET, int(height * percent / 100 * SKETCH_ASPECT) + INSET
        x = INSET if corner in (Corner.TOP_LEFT, Corner.BOTTOM_LEFT) else width - box_w - INSET
        y = INSET if corner in (Corner.TOP_LEFT, Corner.TOP_RIGHT) else height - box_h - INSET
        self.delete("all")
        self.create_rectangle(x, y, x + box_w, y + box_h, fill=ACCENT, outline="")

    def show_image(self, path: str) -> None:
        image = tk.PhotoImage(file=path)
        width, height = self.size
        # PhotoImage only shrinks by whole factors, so round up: the whole frame must fit.
        factor = max(1, -(-image.width() // width), -(-image.height() // height))
        self._image = image.subsample(factor)
        self.delete("all")
        self.create_image(width // 2, height // 2, image=self._image)
