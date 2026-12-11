from __future__ import annotations
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from PyQt6.QtGui import QColor

from ...models.message import Message
from ...utils.helpers import format_time

class MessageBubble(QWidget):

    def __init__(self, message: Message, dark: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.message = message
        self.dark = dark

        outer = QHBoxLayout(self)
        outer.setContentsMargins(18, 4, 18, 4)
        outer.setSpacing(0)

        self.bubble = QFrame()
        self.bubble.setMaximumWidth(560)
        bubble_color = 'white' if message.outgoing else ('#2C2C2E' if dark else '#E9E9EB')
        text_color = 'white' if message.outgoing else ('#F5F5F7' if dark else '#1D1D1F')
        meta_color = 'rgba(255,255,255,0.72)' if message.outgoing else '#8E8E93'
        radius = '18px'
        self.bubble.setStyleSheet(
            f'QFrame {{ background: {bubble_color}; border-radius: {radius}; }}'
            f'QLabel {{ color: {text_color}; background: transparent; border: none; }}'
        )
        