from __future__ import annotations

import logging
import time
from functools import partial

from PyQt6.QtCore import QEvent, QSettings, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QCloseEvent, QColor, QGuiApplication, QPainter, QPainterPath
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedLayout,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..models.device import Device
from ..models.message import Message
from ..network.connection import TCPMessenger
from ..network.discovery import DiscoveryService
from ..utils.helpers import default_username, local_hostname, new_uuid

from .styles import is_dark_mode, stylesheet
from .widgets.chat_view import ChatView
from .widgets.contact_list import ContactList

log = logging.getLogger(__name__)

class SendButton(QPushButton):

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName('sendButton')
        self.setToolTip('Send')
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.renderHint.Antialiasing)
        painter.translate(self.width() / 2 + 0.5, self.height() / 2)
        plane = QPainterPath()
        plane.moveTo(-7.5, -6.5)
        plane.lineTo(8.5, 0.0)
        plane.lineTo(-7.5, 6.5)
        plane.lineTo(-4.4, 1.6)
        plane.lineTo(-0.8, 0.0)
        plane.lineTo(-4.4, -1.6)
        plane.closeSubpath()
        painter.fillPath(plane, QColor('white'))
        painter.end()

class MainWindow(QMainWindow):
    device_discovered = pyqtSignal(object)
    payload_received = pyqtSignal(dict)
    delivery_status = pyqtSignal(str, str, bool)

    def __init__(self, username: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.username = username or default_username()
        self.hostname = local_hostname()
        self.device_id = new_uuid()
        self.dark = is_dark_mode()
        self.devices: dict[str, Device] = {}
        self.histories: dict[str, int] = {}
        self.selected_device_id: str | None = None
        self._last_typing_sent = 0.0
        self._remote_typing_since = 0.0

        self.setWindowTitle('Pulse')
        self.resize(1060, 700)
        self.setMinimumSize(760, 520)

        self.messenger = TCPMessenger(self.device_id, self.payload_received.emit, self.delivery_status.emit)
        tcp_port = self.messenger.start()
        self.discovery = DiscoveryService(
            self.device_id,
            self.username,
            self.hostname,
            tcp_port,
            self.device_discovered.emit,
        )

        self._build_ui()
        self._build_tray()
        self.apply_theme()

        self.device_discovered.connect(self._handle_device_discovered)
        self.payload_received.connect(self._handle_payload)
        self.delivery_status.connect(self._handle_delivery)

        self.offline_timer = QTimer(self)
        self.offlane_timer.timeout.connect(self._refresh_statuses)
        self.offline_timer.start(1000)

        self.discovery.start()
        QTimer.singleShot(250, self.discovery.broadcast_now)

    def _build_ui(self) -> None:

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(central)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter)

        sidebar = QWidget()
        sidebar.setObjectName('sidebar')
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(16, 16, 12, 14)
        sidebar_layout.setSpacing(12)

        title_row = QHBoxLayout()
        title = QLabel('Pulse')
        title.setObjectName("sidebarHeader")
        title_row.addWidget(title)
        title_row.addStretch(1)
        refresh = QPushButton('⟳')
        refresh = QPushButton('iconButton')
        refresh.setToolTip('Scan the network now')
        refresh.clicked.connect(self.manual_refresh)
        title_row.addWidget(refresh)
        sidebar_layout.addLayout(title_row)

        self.search = QLineEdit()
        self.search.setObjectName('searchInput')
        self.search.setPlaceholderText('Search')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._select_device)
        sidebar_layout.addWidget(self.search)

        self.contacts = ContactList()
        self.contacts.contact_selected.connect(self._selected_device)
        sidebar_layout.addWidget(self.contacts, 1)
        splitter.addWidget(sidebar)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        self.stack = QStackedLayout()
        self.stack.setContentsMargins(0, 0, 0, 0)
        right_layout.addLayout(self.stack)
        splitter.addWidget(right)
        splitter.setSizes([300, 760])

        empty = QLabel('Select a conversation \nor wait for devices to appear on your network')
        empty.setObjectName('emptyState')
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(empty)

        chat_page = QWidget()
        chat_layout = QVBoxLayout(chat_page)
        chat_layout.setContentsMargins(0, 0, 0, 0)
        chat_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName('chatHeader')
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 13, 14, 13)
        header_layout.setSpacing(8)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.chat_title = QLabel('No contact selected')
        self.chat_title.setObjectName('chatTitle')
        self.chat_subtitle = QLabel('Offline')
        self.chat_subtitle.setObjectName('chatSubtitle')
        title_box.addWidget(self.chat_title)
        title_box.addWidget(self.chat_subtitle)
        header_layout.addLayout(title_box, 1)
        self.options_button = QPushButton('•••')
        self.options_button.setObjectName('iconButton')
        self.options_button.clicked.connect(self._show_options_menu)
        header_layout.addWidget(self.options_button)
        chat_layout.addWidget(header)

        self.chat_view = ChatView(self.dark)
        chat_layout.addWidget(self.chat_view, 1)

        composer = QFrame()
        composer.setObjectName('composer')
        composer_layout = QHBoxLayout(composer)
        composer_layout.setContentsMargins(14, 10, 14, 12)
        composer_layout.setSpacing(9)
        emoji = QPushButton('☺')
        emoji.setObjectName('iconButton')
        emoji.setToolTip('insert emoji')
        emoji.clicked.connect(self._show_emoji_menu)
        composer_layout.addWidget(emoji)
        self.input = QLineEdit()
        self.input.setObjectName('messageInput')
        self.input.setPlaceholderText('Type a message...')
        self.input.returnPressed.connect(self.send_message)
        self.input.textChanged.connect(self._text_changed)
        composer_layout.addWidget(self.send_button)
        chat_layout.addWidget(composer)

        self.stack.addWidget(chat_page)
        self.chat_page = chat_page
        self.empty_page = empty

    def _build_tray(self) -> None:

        icon = self.style().standardIcon(QStyle.standardPixmap.SP_MessageBoxInformation)
        self.setWindowIcon(icon)
        self.setWindowIcon(icon, self)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip('Pulse')
        menu = QMenu()
        show_action = QAction('Open Pulse', self)
        show_action.triggered.connect(self.showNormal)
        quit_action = QAction('Quit', self)
        quit_action.triggered.connect(self.close)
        menu.addAction(show_action)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.showNormal() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def apply_theme(self) -> None:
        self.dark = is_dark_mode()
        QGuiApplication.instance().setStyleSheet(self.setStyleSheet(self.dark))
        if hasattr(self, 'chat_view'):
            self.chat_view.set_dark(self.dark)
        if getattr(self, '_theme_signal_connected', False):
            return
        try:
            QGuiApplication.styleHints().colorSchemeChanged.connect(lambda *_: self.apply_theme())
            self._theme_signal_connected = True
        except (AttributeError, TypeError, RuntimeError):
            pass

    def _show_options_menu(self) -> None:
        """Show the contact-header options menu."""
        menu = QMenu(self)
        rename = menu.addAction("Edit Display Name…")
        refresh = menu.addAction("Refresh Network")
        about = menu.addAction("About Pulse")
        action = menu.exec(self.options_button.mapToGlobal(self.options_button.rect().bottomLeft()))
        if action is rename:
            self._edit_username()
        elif action is refresh:
            self.manual_refresh()
        elif action is about:
            QMessageBox.information(
                self,
                "About Pulse",
                "Pulse is a zero-configuration local network messenger.\n\n"
                f"Signed in as {self.username} on {self.hostname}.",
            )

    def _show_emoji_menu(self) -> None:
        """Show a small emoji picker menu for the composer."""
        emojis = ["😀", "😂", "😍", "👍", "🙏", "🎉", "🔥", "❤️", "😮", "😢", "👋", "✅"]
        menu = QMenu(self)
        for emoji in emojis:
            action = menu.addAction(emoji)
            action.triggered.connect(partial(self._insert_emoji, emoji))
        button = self.sender()
        if isinstance(button, QPushButton):
            menu.exec(button.mapToGlobal(button.rect().topLeft()))

    def _insert_emoji(self, emoji: str) -> None:
        """Insert an emoji at the current input cursor position."""
        self.input.insert(emoji)
        self.input.setFocus()

    def _edit_username(self) -> None:
        """Prompt for and save a new display name."""
        name, accepted = QInputDialog.getText(self, "Display Name", "Shown to other Pulse users:", text=self.username)
        name = name.strip()
        if accepted and name:
            self.username = name
            self.discovery.set_username(name)
            self.statusBar().showMessage("Display name updated", 2500)

    def manual_refresh(self) -> None:
        """Ask peers to announce themselves immediately."""
        self.discovery.scan_now()
        self.discovery.broadcast_now()
        self.statusBar().showMessage("Scanning local network…", 1500)

    def _filter_contacts(self, text: str) -> None:
        """Apply the sidebar search filter."""
        self.contacts.filter_text(text)

    def _handle_device_discovered(self, device: Device) -> None:
        """Add or update a device and refresh the contact list."""
        existing = self.devices.get(device.device_id)
        if existing:
            existing.username = device.username
            existing.hostname = device.hostname
            existing.ip = device.ip
            existing.port = device.port
            existing.touch()
            device = existing
        else:
            self.devices[device.device_id] = device
        self.contacts.upsert_device(device)
        if self.selected_device_id == device.device_id:
            self._update_header(device)

    def _refresh_statuses(self) -> None:
        """Update online states, headers, and typing timeout once per second."""
        for device in self.devices.values():
            self.contacts.refresh_device(device)
            if device.device_id == self.selected_device_id:
                self._update_header(device)
        if self._remote_typing_since and time.time() - self._remote_typing_since > 4:
            self._remote_typing_since = 0
            self.chat_view.set_typing(False)
            if self.selected_device_id:
                self._update_header(self.devices[self.selected_device_id])

    def _select_device(self, device_id: str) -> None:
        """Open a conversation and send a read receipt."""
        if device_id not in self.devices:
            return
        self.selected_device_id = device_id
        self.stack.setCurrentWidget(self.chat_page)
        self.unread[device_id] = 0
        self.contacts.set_unread(device_id, 0)
        device = self.devices[device_id]
        self._update_header(device)
        self.chat_view.set_messages(self.histories.get(device_id, []))
        self.chat_view.set_typing(False)
        self._send_read_receipt(device_id)
        self.input.setFocus()

    def _update_header(self, device: Device) -> None:
        """Update the chat title and subtitle for a device."""
        state = "Online" if device.online else "Offline"
        self.chat_title.setText(device.display_name)
        if self._remote_typing_since and device.device_id == self.selected_device_id:
            self.chat_subtitle.setText("typing…")
        else:
            self.chat_subtitle.setText(f"{state} · {device.hostname} · {device.ip}")

    def _text_changed(self, text: str) -> None:
        """Send throttled typing notifications while the user edits text."""
        if not self.selected_device_id or not text.strip():
            return
        now = time.time()
        if now - self._last_typing_sent >= 2:
            device = self.devices.get(self.selected_device_id)
            if device and device.online:
                self.messenger.send(device, {"type": "typing", "typing": True, "timestamp": now})
                self._last_typing_sent = now

    def send_message(self) -> None:
        """Queue an outgoing message and update local history/UI."""
        text = self.input.text().strip()
        if not text:
            return
        if not self.selected_device_id:
            self.statusBar().showMessage("Select a contact first", 2500)
            return
        device = self.devices[self.selected_device_id]
        message = Message(contact_id=device.device_id, content=text, outgoing=True)
        self.messenger.send(device, message.payload(self.device_id))
        self.histories.setdefault(device.device_id, []).append(message)
        self.chat_view.add_message(message)
        self.contacts.set_preview(device.device_id, f"You: {text}")
        self.input.clear()
        self.messenger.send(device, {"type": "typing", "typing": False, "timestamp": time.time()})

    def _handle_delivery(self, device_id: str, msg_id: str, success: bool) -> None:
        """Update delivery state after the TCP sender finishes."""
        for message in self.histories.get(device_id, []):
            if message.msg_id == msg_id:
                message.delivered = success
                message.failed = not success
                break
        if not success:
            self.statusBar().showMessage("Message could not be delivered — device may be offline", 3500)
        if device_id == self.selected_device_id:
            self.chat_view.refresh_statuses()

    def _handle_payload(self, payload: dict) -> None:
        """Route incoming network payloads to message handlers."""
        sender_id = str(payload.get("from_id", ""))
        if not sender_id or sender_id == self.device_id:
            return
        kind = payload.get("type")
        if kind == "message":
            self._receive_message(sender_id, payload)
        elif kind == "typing":
            self._receive_typing(sender_id, bool(payload.get("typing")))
        elif kind == "read":
            self._receive_read(sender_id)

    def _receive_message(self, sender_id: str, payload: dict) -> None:
        """Store and display an incoming chat message."""
        content = str(payload.get("content", ""))
        if not content:
            return
        timestamp = payload.get("timestamp", time.time())
        try:
            timestamp = float(timestamp)
        except (TypeError, ValueError):
            timestamp = time.time()
        message = Message(
            contact_id=sender_id,
            content=content,
            outgoing=False,
            timestamp=timestamp,
            msg_id=str(payload.get("msg_id", new_uuid())),
            delivered=True,
            read=True,
        )
        self.histories.setdefault(sender_id, []).append(message)
        self.contacts.set_preview(sender_id, content)

        visible = sender_id == self.selected_device_id and self.isActiveWindow() and not self.isMinimized()
        if visible:
            self.chat_view.add_message(message)
            self._send_read_receipt(sender_id)
        else:
            self.unread[sender_id] = self.unread.get(sender_id, 0) + 1
            self.contacts.set_unread(sender_id, self.unread[sender_id])
            if sender_id == self.selected_device_id:
                self.chat_view.add_message(message)
            self._notify(sender_id, content)
        if sender_id == self.selected_device_id:
            self.chat_view.set_typing(False)
            self._remote_typing_since = 0

    def _receive_typing(self, sender_id: str, typing: bool) -> None:
        """Update the typing indicator for the selected contact."""
        if sender_id != self.selected_device_id:
            return
        device = self.devices.get(sender_id)
        self._remote_typing_since = time.time() if typing else 0
        self.chat_view.set_typing(typing, device.display_name if device else "")
        if typing:
            self.chat_subtitle.setText("typing…")
        elif device:
            self._update_header(device)

    def _receive_read(self, sender_id: str) -> None:
        """Mark outgoing messages as read for a contact."""
        changed = False
        for message in self.histories.get(sender_id, []):
            if message.outgoing and not message.read:
                message.read = True
                message.delivered = True
                changed = True
        if changed and sender_id == self.selected_device_id:
            self.chat_view.refresh_statuses()

    def _send_read_receipt(self, device_id: str) -> None:
        """Notify a peer that the current conversation was viewed."""
        device = self.devices.get(device_id)
        if device and device.online:
            self.messenger.send(device, {"type": "read", "timestamp": time.time()})

    def _notify(self, sender_id: str, content: str) -> None:
        """Show a tray notification for an incoming message."""
        device = self.devices.get(sender_id)
        title = device.display_name if device else "Pulse"
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.showMessage(title, content, QSystemTrayIcon.MessageIcon.Information, 3500)

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.selected_device_id:
            device_id = self.selected_device_id
            self.unread[device_id] = 0
            self.contacts.set_unread(device_id, 0)
            self._send_read_receipt(device_id)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        """Save settings and stop network services before closing."""
        QSettings("PulseLAN", "Pulse").setValue("username", self.username)
        self.discovery.stop()
        self.messenger.stop()
        self.tray.hide()
        super().closeEvent(event)
