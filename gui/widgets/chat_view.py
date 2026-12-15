from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from ...models.message import Message

from .message_bubble import MessageBubble


class ChatView(QWidget):
    """Scrollable transcript plus a lightweight typing indicator."""

    def __init__(self, dark: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.dark = dark
        self._messages: list[Message] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("chatScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.container = QWidget()
        self.container.setObjectName("chatContainer")
        self.messages_layout = QVBoxLayout(self.container)
        self.messages_layout.setContentsMargins(0, 12, 0, 12)
        self.messages_layout.setSpacing(2)
        self.messages_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)

        self.typing_label = QLabel("typing…")
        self.typing_label.setObjectName("typingLabel")
        self.typing_label.hide()
        root.addWidget(self.typing_label)


    def set_dark(self, dark: bool) -> None:
        """Switch bubble colors and rebuild the transcript for the new theme."""
        if self.dark == dark:
            return
        self.dark = dark
        self.set_messages(self._messages)

    def add_message(self, message: Message) -> None:
        """Append a message bubble and scroll to the bottom."""
        self._messages.append(message)
        bubble = MessageBubble(message, self.dark)
        self.messages_layout.insertWidget(self.messages_layout.count() - 1, bubble)
        self.scroll_to_bottom()

    def set_messages(self, messages: list[Message]) -> None:
        """Replace the visible transcript with a saved history."""
        self._messages = list(messages)
        while self.messages_layout.count() > 1:
            item = self.messages_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for message in self._messages:
            self.messages_layout.insertWidget(self.messages_layout.count() - 1, MessageBubble(message, self.dark))
        self.scroll_to_bottom()

    def refresh_statuses(self) -> None:
        """Refresh delivery/read labels on all visible bubbles."""
        for index in range(self.messages_layout.count() - 1):
            widget = self.messages_layout.itemAt(index).widget()
            if isinstance(widget, MessageBubble):
                widget.refresh_status()
        self.scroll_to_bottom()

    def set_typing(self, typing: bool, name: str = "") -> None:
        """Show or hide the remote typing indicator."""
        self.typing_label.setText(f"{name} is typing…" if name else "typing…")
        self.typing_label.setVisible(typing)
        if typing:
            self.scroll_to_bottom()

    def scroll_to_bottom(self) -> None:
        """Move the transcript scrollbar to the newest message."""
        self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum())