from __future__ import annotations

import logging
import os
import time
from functools import partial
from pathlib import Path

from PyQt6.QtCore import QEvent, QSettings, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QCloseEvent, QColor, QGuiApplication, QPainter, QPainterPath
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QFileDialog,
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

from ..config import FILE_TRANSFER_TIMEOUT_SECONDS, MAX_FILE_SIZE
from ..models.device import Device
from ..models.file_transfer import FileTransfer
from ..models.group import Group
from ..models.message import Message
from ..network.connection import TCPMessenger
from ..network.discovery import DiscoveryService
from ..utils.files import decode_chunk, downloads_dir, format_size, guess_mime, unique_download_path
from ..utils.helpers import default_username, local_hostname, new_uuid

from .styles import is_dark_mode, stylesheet
from .widgets.chat_view import ChatView
from .widgets.contact_list import ContactList
from .widgets.group_dialog import GroupCreateDialog

log = logging.getLogger(__name__)


class SendButton(QPushButton):
    """Circular composer button with a crisp vector paper-plane glyph."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sendButton")
        self.setToolTip("Send")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2 + 0.5, self.height() / 2)
        plane = QPainterPath()
        plane.moveTo(-7.5, -6.5)
        plane.lineTo(8.5, 0.0)
        plane.lineTo(-7.5, 6.5)
        plane.lineTo(-4.4, 1.6)
        plane.lineTo(-0.8, 0.0)
        plane.lineTo(-4.4, -1.6)
        plane.closeSubpath()
        painter.fillPath(plane, QColor("white"))
        painter.end()


class MainWindow(QMainWindow):
    device_discovered = pyqtSignal(object)
    payload_received = pyqtSignal(dict)
    delivery_status = pyqtSignal(str, str, bool)
    file_progress = pyqtSignal(str, int, int)

    def __init__(self, username: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.username = username or default_username()
        self.hostname = local_hostname()
        self.device_id = new_uuid()
        self.dark = is_dark_mode()
        self.devices: dict[str, Device] = {}
        self.histories: dict[str, list[Message]] = {}
        self.unread: dict[str, int] = {}
        self.groups: dict[str, Group] = {}
        self.file_transfers: dict[str, FileTransfer] = {}
        self.downloads_dir = downloads_dir()
        self.selected_device_id: str | None = None
        self._last_typing_sent = 0.0
        self._remote_typing_since = 0.0

        self.setWindowTitle("Pulse")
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
        self.file_progress.connect(self._handle_file_progress)

        self.offline_timer = QTimer(self)
        self.offline_timer.timeout.connect(self._refresh_statuses)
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
        sidebar.setObjectName("sidebar")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(16, 16, 12, 14)
        sidebar_layout.setSpacing(12)

        title_row = QHBoxLayout()
        title = QLabel("Pulse")
        title.setObjectName("sidebarHeader")
        title_row.addWidget(title)
        title_row.addStretch(1)
        refresh = QPushButton("⟳")
        refresh.setObjectName("iconButton")
        refresh.setToolTip("Scan the network now")
        refresh.clicked.connect(self.manual_refresh)
        title_row.addWidget(refresh)
        sidebar_layout.addLayout(title_row)

        self.search = QLineEdit()
        self.search.setObjectName("searchInput")
        self.search.setPlaceholderText("Search")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter_contacts)
        sidebar_layout.addWidget(self.search)

        new_group = QPushButton("New Group")
        new_group.setObjectName("newGroupButton")
        new_group.clicked.connect(self._create_group)
        sidebar_layout.addWidget(new_group)

        self.contacts = ContactList()
        self.contacts.contact_selected.connect(self._select_device)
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

        empty = QLabel("Select a conversation\nor wait for devices to appear on your network")
        empty.setObjectName("emptyState")
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(empty)

        chat_page = QWidget()
        chat_layout = QVBoxLayout(chat_page)
        chat_layout.setContentsMargins(0, 0, 0, 0)
        chat_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("chatHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 13, 14, 13)
        header_layout.setSpacing(8)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.chat_title = QLabel("No contact selected")
        self.chat_title.setObjectName("chatTitle")
        self.chat_subtitle = QLabel("Offline")
        self.chat_subtitle.setObjectName("chatSubtitle")
        title_box.addWidget(self.chat_title)
        title_box.addWidget(self.chat_subtitle)
        header_layout.addLayout(title_box, 1)
        self.options_button = QPushButton("•••")
        self.options_button.setObjectName("iconButton")
        self.options_button.clicked.connect(self._show_options_menu)
        header_layout.addWidget(self.options_button)
        chat_layout.addWidget(header)

        self.chat_view = ChatView(self.dark)
        chat_layout.addWidget(self.chat_view, 1)

        composer = QFrame()
        composer.setObjectName("composer")
        composer_layout = QHBoxLayout(composer)
        composer_layout.setContentsMargins(14, 10, 14, 12)
        composer_layout.setSpacing(9)
        attach = QPushButton("📎")
        attach.setObjectName("iconButton")
        attach.setToolTip("Send file")
        attach.clicked.connect(self._send_file)
        composer_layout.addWidget(attach)
        emoji = QPushButton("☺")
        emoji.setObjectName("iconButton")
        emoji.setToolTip("Insert emoji")
        emoji.clicked.connect(self._show_emoji_menu)
        composer_layout.addWidget(emoji)
        self.input = QLineEdit()
        self.input.setObjectName("messageInput")
        self.input.setPlaceholderText("Type a message...")
        self.input.returnPressed.connect(self.send_message)
        self.input.textChanged.connect(self._text_changed)
        composer_layout.addWidget(self.input, 1)
        self.send_button = SendButton()
        self.send_button.clicked.connect(self.send_message)
        composer_layout.addWidget(self.send_button)
        chat_layout.addWidget(composer)

        self.stack.addWidget(chat_page)
        self.chat_page = chat_page
        self.empty_page = empty

    def _build_tray(self) -> None:
        icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation)
        self.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Pulse")
        menu = QMenu()
        show_action = QAction("Open Pulse", self)
        show_action.triggered.connect(self.showNormal)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.close)
        menu.addAction(show_action)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.showNormal() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def apply_theme(self) -> None:
        self.dark = is_dark_mode()
        QGuiApplication.instance().setStyleSheet(stylesheet(self.dark))
        if hasattr(self, "chat_view"):
            self.chat_view.set_dark(self.dark)
        if getattr(self, "_theme_signal_connected", False):
            return
        try:
            QGuiApplication.styleHints().colorSchemeChanged.connect(lambda *_: self.apply_theme())
            self._theme_signal_connected = True
        except (AttributeError, TypeError, RuntimeError):
            pass

    def _show_options_menu(self) -> None:
        menu = QMenu(self)
        rename = menu.addAction("Edit Display Name…")
        new_group = menu.addAction("New Group")
        refresh = menu.addAction("Refresh Network")
        about = menu.addAction("About Pulse")
        action = menu.exec(self.options_button.mapToGlobal(self.options_button.rect().bottomLeft()))
        if action is rename:
            self._edit_username()
        elif action is new_group:
            self._create_group()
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
        emojis = ["😀", "😂", "😍", "👍", "🙏", "🎉", "🔥", "❤️", "😮", "😢", "👋", "✅"]
        menu = QMenu(self)
        for emoji in emojis:
            action = menu.addAction(emoji)
            action.triggered.connect(partial(self._insert_emoji, emoji))
        button = self.sender()
        if isinstance(button, QPushButton):
            menu.exec(button.mapToGlobal(button.rect().topLeft()))

    def _insert_emoji(self, emoji: str) -> None:
        self.input.insert(emoji)
        self.input.setFocus()

    def _edit_username(self) -> None:
        name, accepted = QInputDialog.getText(self, "Display Name", "Shown to other Pulse users:", text=self.username)
        name = name.strip()
        if accepted and name:
            self.username = name
            self.discovery.set_username(name)
            self.statusBar().showMessage("Display name updated", 2500)

    def manual_refresh(self) -> None:
        self.discovery.scan_now()
        self.discovery.broadcast_now()
        self.statusBar().showMessage("Scanning local network…", 1500)

    def _filter_contacts(self, text: str) -> None:
        self.contacts.filter_text(text)

    def _group_device_id(self, group_id: str) -> str:
        return f"group:{group_id}"

    def _group_for_device_id(self, device_id: str) -> Group | None:
        if not device_id.startswith("group:"):
            return None
        return self.groups.get(device_id.split(":", 1)[1])

    def _group_device(self, group: Group) -> Device:
        return Device(
            device_id=self._group_device_id(group.group_id),
            username=group.name,
            hostname="Group",
            ip="",
            port=0,
            is_group=True,
        )

    def _upsert_group(self, group: Group) -> Device:
        self.groups[group.group_id] = group
        device = self._group_device(group)
        existing = self.devices.get(device.device_id)
        if existing is not None:
            existing.username = device.username
            existing.hostname = device.hostname
            existing.is_group = True
            device = existing
        else:
            self.devices[device.device_id] = device
        self.contacts.upsert_device(device)
        if self.selected_device_id == device.device_id:
            self._update_header(device)
        return device

    def _ensure_group(self, group_id: str, name: str = "Group", member_ids: list[str] | None = None) -> Group:
        group = self.groups.get(group_id)
        if group is None:
            group = Group(group_id=group_id, name=name or "Group", member_ids=list(member_ids or []))
            self._upsert_group(group)
            return group
        changed = False
        if name and group.name != name:
            group.name = name
            changed = True
        if member_ids is not None and set(member_ids) != set(group.member_ids):
            group.member_ids = list(member_ids)
            changed = True
        if changed:
            self._upsert_group(group)
        return group

    def _online_group_members(self, group: Group) -> list[Device]:
        members: list[Device] = []
        for member_id in group.member_ids:
            if member_id == self.device_id:
                continue
            device = self.devices.get(member_id)
            if device is not None and device.online and not device.is_group:
                members.append(device)
        return members

    def _create_group(self) -> None:
        candidates = [device for device in self.devices.values() if device.online and not device.is_group]
        if not candidates:
            self.statusBar().showMessage("No online devices found", 2500)
            return
        dialog = GroupCreateDialog(candidates, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name = dialog.name_edit.text().strip() or "Group"
        member_ids = dialog.selected_device_ids()
        if not member_ids:
            self.statusBar().showMessage("Select at least one member", 2500)
            return
        group_id = new_uuid()
        member_ids = [self.device_id, *member_ids]
        group = Group(group_id=group_id, name=name, member_ids=member_ids)
        device = self._upsert_group(group)
        invite = {
            "type": "group_invite",
            "group_id": group_id,
            "name": name,
            "member_ids": member_ids,
            "timestamp": time.time(),
        }
        sent = 0
        for member_id in member_ids:
            if member_id == self.device_id:
                continue
            target = self.devices.get(member_id)
            if target is not None and target.online:
                if self.messenger.send(target, invite):
                    sent += 1
        self.contacts.select_device(device.device_id)
        self.statusBar().showMessage(f"Group created — invite sent to {sent} device(s)", 3000)

    def _receive_group_invite(self, sender_id: str, payload: dict) -> None:
        group_id = str(payload.get("group_id", ""))
        if not group_id:
            return
        member_ids = payload.get("member_ids") or []
        if not isinstance(member_ids, list):
            member_ids = []
        member_ids = [str(member_id) for member_id in member_ids if str(member_id)]
        if self.device_id not in member_ids:
            member_ids.append(self.device_id)
        name = str(payload.get("name", "Group"))
        existed = group_id in self.groups
        group = self._ensure_group(group_id, name=name, member_ids=member_ids)
        if not existed:
            self._notify_group_invite(group, sender_id)

    def _notify_group_invite(self, group: Group, sender_id: str) -> None:
        sender = self.devices.get(sender_id)
        sender_name = sender.display_name if sender else "A device"
        title = f"{sender_name} added you to a group"
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.showMessage(title, group.name, QSystemTrayIcon.MessageIcon.Information, 3500)
        self.statusBar().showMessage(f"Added to group: {group.name}", 3000)

    def _handle_device_discovered(self, device: Device) -> None:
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
        for group in self.groups.values():
            device = self.devices.get(self._group_device_id(group.group_id))
            if device is None:
                continue
            if self._online_group_members(group):
                device.touch()
        for device in self.devices.values():
            self.contacts.refresh_device(device)
            if device.device_id == self.selected_device_id:
                self._update_header(device)
        self._expire_file_transfers()
        if self._remote_typing_since and time.time() - self._remote_typing_since > 4:
            self._remote_typing_since = 0
            self.chat_view.set_typing(False)
            if self.selected_device_id:
                self._update_header(self.devices[self.selected_device_id])

    def _select_device(self, device_id: str) -> None:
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
        group = self._group_for_device_id(device.device_id)
        if group is not None:
            online = bool(self._online_group_members(group))
            state = "Online" if online else "Offline"
            self.chat_title.setText(group.name)
            if self._remote_typing_since and device.device_id == self.selected_device_id:
                self.chat_subtitle.setText("typing…")
            else:
                self.chat_subtitle.setText(f"{state} · Group · {len(group.member_ids)} members")
            return
        state = "Online" if device.online else "Offline"
        self.chat_title.setText(device.display_name)
        if self._remote_typing_since and device.device_id == self.selected_device_id:
            self.chat_subtitle.setText("typing…")
        else:
            self.chat_subtitle.setText(f"{state} · {device.hostname} · {device.ip}")

    def _text_changed(self, text: str) -> None:
        if not self.selected_device_id or not text.strip():
            return
        now = time.time()
        if now - self._last_typing_sent < 2:
            return
        group = self._group_for_device_id(self.selected_device_id)
        if group is not None:
            payload = {"type": "typing", "typing": True, "timestamp": now, "group_id": group.group_id, "from_name": self.username}
            for member in self._online_group_members(group):
                self.messenger.send(member, payload)
            self._last_typing_sent = now
            return
        device = self.devices.get(self.selected_device_id)
        if device and device.online:
            self.messenger.send(device, {"type": "typing", "typing": True, "timestamp": now})
            self._last_typing_sent = now

    def send_message(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        if not self.selected_device_id:
            self.statusBar().showMessage("Select a conversation first", 2500)
            return
        conversation_id = self.selected_device_id
        group = self._group_for_device_id(conversation_id)
        message = Message(
            contact_id=conversation_id,
            content=text,
            outgoing=True,
            group_id=group.group_id if group else None,
            group_name=group.name if group else None,
            sender_name=self.username,
        )
        timestamp = time.time()
        if group is not None:
            members = self._online_group_members(group)
            if not members:
                self.statusBar().showMessage("No online group members", 2500)
                return
            payload = {
                "type": "message",
                "msg_id": message.msg_id,
                "from_id": self.device_id,
                "from_name": self.username,
                "group_id": group.group_id,
                "group_name": group.name,
                "content": text,
                "timestamp": timestamp,
            }
            for member in members:
                self.messenger.send(member, payload)
            stop_typing = {"type": "typing", "typing": False, "group_id": group.group_id, "timestamp": timestamp}
            for member in members:
                self.messenger.send(member, stop_typing)
        else:
            device = self.devices[conversation_id]
            self.messenger.send(device, message.payload(self.device_id))
            self.messenger.send(device, {"type": "typing", "typing": False, "timestamp": timestamp})
        self.histories.setdefault(conversation_id, []).append(message)
        self.chat_view.add_message(message)
        self.contacts.set_preview(conversation_id, f"You: {text}")
        self.input.clear()

    def _handle_delivery(self, device_id: str, msg_id: str, success: bool) -> None:
        transfer = self.file_transfers.get(msg_id)
        if transfer is not None:
            if not success and transfer.status in {"pending", "sending", "receiving"}:
                transfer.status = "failed"
                self._update_file_message(transfer.conversation_id, msg_id, "failed")
            if transfer.conversation_id == self.selected_device_id:
                self.chat_view.refresh_statuses()
            return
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
        sender_id = str(payload.get("from_id", ""))
        if not sender_id or sender_id == self.device_id:
            return
        kind = payload.get("type")
        if kind == "group_invite":
            self._receive_group_invite(sender_id, payload)
        elif kind in {"file_offer", "file_chunk", "file_done", "file_status"}:
            self._handle_file_payload(sender_id, payload)
        elif kind == "message":
            self._receive_message(sender_id, payload)
        elif kind == "typing":
            self._receive_typing(sender_id, payload)
        elif kind == "read":
            self._receive_read(sender_id, payload)

    def _receive_message(self, sender_id: str, payload: dict) -> None:
        content = str(payload.get("content", ""))
        if not content:
            return
        timestamp = payload.get("timestamp", time.time())
        try:
            timestamp = float(timestamp)
        except (TypeError, ValueError):
            timestamp = time.time()
        group_id = str(payload.get("group_id", "")) or None
        group = None
        conversation_id = sender_id
        group_name = None
        if group_id:
            group = self._ensure_group(group_id, name=str(payload.get("group_name") or "Group"))
            conversation_id = self._group_device_id(group_id)
            group_name = group.name
        sender = self.devices.get(sender_id)
        sender_name = str(payload.get("from_name") or (sender.display_name if sender else sender_id))
        message = Message(
            contact_id=conversation_id,
            content=content,
            outgoing=False,
            timestamp=timestamp,
            msg_id=str(payload.get("msg_id", new_uuid())),
            delivered=True,
            read=True,
            group_id=group_id,
            group_name=group_name,
            sender_name=sender_name,
        )
        preview = f"{sender_name}: {content}" if group_id else content
        self._incoming_message(conversation_id, message, preview)

    def _incoming_message(self, conversation_id: str, message: Message, preview: str) -> None:
        self.histories.setdefault(conversation_id, []).append(message)
        self.contacts.set_preview(conversation_id, preview)

        visible = conversation_id == self.selected_device_id and self.isActiveWindow() and not self.isMinimized()
        if visible:
            self.chat_view.add_message(message)
            self._send_read_receipt(conversation_id)
        else:
            self.unread[conversation_id] = self.unread.get(conversation_id, 0) + 1
            self.contacts.set_unread(conversation_id, self.unread[conversation_id])
            if conversation_id == self.selected_device_id:
                self.chat_view.add_message(message)
            self._notify_conversation(conversation_id, preview)
        if conversation_id == self.selected_device_id:
            self.chat_view.set_typing(False)
            self._remote_typing_since = 0

    def _conversation_title(self, conversation_id: str) -> str:
        group = self._group_for_device_id(conversation_id)
        if group is not None:
            return group.name
        device = self.devices.get(conversation_id)
        return device.display_name if device else "Pulse"

    def _notify_conversation(self, conversation_id: str, content: str) -> None:
        title = self._conversation_title(conversation_id)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.showMessage(title, content, QSystemTrayIcon.MessageIcon.Information, 3500)

    def _receive_typing(self, sender_id: str, payload: dict) -> None:
        typing = bool(payload.get("typing"))
        group_id = str(payload.get("group_id", "")) or None
        if group_id:
            if self.selected_device_id != self._group_device_id(group_id):
                return
            sender = self.devices.get(sender_id)
            name = str(payload.get("from_name") or (sender.display_name if sender else "Someone"))
        else:
            if sender_id != self.selected_device_id:
                return
            sender = self.devices.get(sender_id)
            name = sender.display_name if sender else ""
        self._remote_typing_since = time.time() if typing else 0
        self.chat_view.set_typing(typing, name)
        if typing:
            self.chat_subtitle.setText("typing…")
        elif self.selected_device_id in self.devices:
            self._update_header(self.devices[self.selected_device_id])

    def _receive_read(self, sender_id: str, payload: dict) -> None:
        group_id = str(payload.get("group_id", "")) or None
        conversation_id = self._group_device_id(group_id) if group_id else sender_id
        changed = False
        for message in self.histories.get(conversation_id, []):
            if message.outgoing and not message.read:
                message.read = True
                message.delivered = True
                changed = True
        if changed and conversation_id == self.selected_device_id:
            self.chat_view.refresh_statuses()

    def _send_read_receipt(self, device_id: str) -> None:
        group = self._group_for_device_id(device_id)
        if group is not None:
            payload = {"type": "read", "group_id": group.group_id, "timestamp": time.time()}
            for member in self._online_group_members(group):
                self.messenger.send(member, payload)
            return
        device = self.devices.get(device_id)
        if device and device.online:
            self.messenger.send(device, {"type": "read", "timestamp": time.time()})

    def _send_file(self) -> None:
        if not self.selected_device_id:
            self.statusBar().showMessage("Select a conversation first", 2500)
            return
        path, _ = QFileDialog.getOpenFileName(self, "Send File", "", "All files (*)")
        if not path:
            return
        try:
            size = os.path.getsize(path)
        except OSError:
            self.statusBar().showMessage("Cannot read selected file", 3000)
            return
        if size <= 0:
            self.statusBar().showMessage("Cannot send an empty file", 3000)
            return
        if size > MAX_FILE_SIZE:
            self.statusBar().showMessage(f"File is too large (max {format_size(MAX_FILE_SIZE)})", 3500)
            return
        self._start_outgoing_file(self.selected_device_id, path)

    def _file_targets(self, conversation_id: str) -> tuple[Group | None, list[Device], set[str]]:
        group = self._group_for_device_id(conversation_id)
        if group is not None:
            targets = self._online_group_members(group)
            return group, targets, {device.device_id for device in targets}
        device = self.devices.get(conversation_id)
        if device is not None and device.online and not device.is_group:
            return None, [device], {device.device_id}
        return None, [], set()

    def _start_outgoing_file(self, conversation_id: str, path: str) -> None:
        group, targets, expected_members = self._file_targets(conversation_id)
        if not targets:
            self.statusBar().showMessage("No online recipients for file", 3000)
            return
        size = os.path.getsize(path)
        file_id = new_uuid()
        name = os.path.basename(path)
        message = Message(
            contact_id=conversation_id,
            content="",
            outgoing=True,
            msg_id=file_id,
            kind="file",
            group_id=group.group_id if group else None,
            group_name=group.name if group else None,
            sender_name=self.username,
            file_id=file_id,
            file_name=name,
            file_size=size,
            file_path=path,
            file_status="sending",
        )
        self.file_transfers[file_id] = FileTransfer(
            file_id=file_id,
            conversation_id=conversation_id,
            name=name,
            size=size,
            direction="outgoing",
            group_id=group.group_id if group else None,
            peer_id=None if group is not None else (targets[0].device_id if targets else None),
            status="sending",
            expected_members=expected_members,
        )
        offer = {
            "type": "file_offer",
            "file_id": file_id,
            "msg_id": file_id,
            "name": name,
            "size": size,
            "mime": guess_mime(path),
            "timestamp": time.time(),
        }
        if group is not None:
            offer["group_id"] = group.group_id
            offer["group_name"] = group.name
        queued = 0
        for target in targets:
            on_progress = None if group is not None else (lambda fid, index, total: self.file_progress.emit(fid, index, total))
            if self.messenger.send_file(target, path, offer, on_progress=on_progress):
                queued += 1
        if not queued:
            self.file_transfers[file_id].status = "failed"
            message.file_status = "failed"
            message.failed = True
            self.statusBar().showMessage("Could not queue file transfer", 3000)
        self.histories.setdefault(conversation_id, []).append(message)
        self.chat_view.add_message(message)
        self.contacts.set_preview(conversation_id, f"📎 {name}")
        self.statusBar().showMessage(f"Sending {name}…", 2500)

    def _handle_file_payload(self, sender_id: str, payload: dict) -> None:
        kind = payload.get("type")
        file_id = str(payload.get("file_id", ""))
        if not file_id:
            return
        if kind == "file_offer":
            self._handle_file_offer(sender_id, file_id, payload)
        elif kind == "file_chunk":
            self._handle_file_chunk(file_id, payload)
        elif kind == "file_done":
            self._handle_file_done(sender_id, file_id, payload)
        elif kind == "file_status":
            self._handle_file_status(sender_id, file_id, payload)

    def _handle_file_offer(self, sender_id: str, file_id: str, payload: dict) -> None:
        if file_id in self.file_transfers:
            return
        try:
            size = int(payload.get("size", 0))
        except (TypeError, ValueError):
            size = 0
        name = str(payload.get("name", "file"))
        if size <= 0 or size > MAX_FILE_SIZE:
            self._send_file_status(sender_id, file_id, "rejected", name, size, payload.get("group_id"))
            return
        group_id = str(payload.get("group_id", "")) or None
        group = None
        conversation_id = sender_id
        if group_id:
            group = self._ensure_group(group_id, name=str(payload.get("group_name") or "Group"))
            conversation_id = self._group_device_id(group_id)
        temp_path = str(self.downloads_dir / f".{file_id}.part")
        Path(temp_path).unlink(missing_ok=True)
        message = Message(
            contact_id=conversation_id,
            content="",
            outgoing=False,
            msg_id=file_id,
            kind="file",
            group_id=group_id,
            group_name=group.name if group else None,
            sender_name=self._sender_display_name(sender_id),
            file_id=file_id,
            file_name=name,
            file_size=size,
            file_status="receiving",
        )
        self.file_transfers[file_id] = FileTransfer(
            file_id=file_id,
            conversation_id=conversation_id,
            name=name,
            size=size,
            direction="incoming",
            group_id=group_id,
            peer_id=sender_id,
            status="receiving",
            temp_path=temp_path,
        )
        preview = f"📎 {name} ({format_size(size)})"
        self._incoming_message(conversation_id, message, preview)
        self._send_file_status(sender_id, file_id, "accepted", name, size, group_id)

    def _sender_display_name(self, sender_id: str) -> str:
        sender = self.devices.get(sender_id)
        return sender.display_name if sender else "Unknown"

    def _handle_file_chunk(self, file_id: str, payload: dict) -> None:
        transfer = self.file_transfers.get(file_id)
        if transfer is None or transfer.direction != "incoming" or transfer.status != "receiving" or not transfer.temp_path:
            return
        try:
            data = decode_chunk(str(payload.get("data", "")))
            index = int(payload.get("index", 0))
            total = max(1, int(payload.get("total", 1)))
        except (TypeError, ValueError):
            self._fail_file_transfer(transfer, "Failed")
            return
        try:
            with open(transfer.temp_path, "ab") as target:
                target.write(data)
        except OSError:
            self._fail_file_transfer(transfer, "Failed")
            return
        transfer.progress = int((index + 1) * 100 / total)

    def _handle_file_done(self, sender_id: str, file_id: str, payload: dict) -> None:
        transfer = self.file_transfers.get(file_id)
        if transfer is None or transfer.direction != "incoming" or transfer.status != "receiving":
            return
        received = 0
        if transfer.temp_path and os.path.exists(transfer.temp_path):
            try:
                received = os.path.getsize(transfer.temp_path)
            except OSError:
                received = -1
        if received != transfer.size:
            self._fail_file_transfer(transfer, "Failed")
            self._send_file_status(sender_id, file_id, "failed", transfer.name, transfer.size, transfer.group_id)
            return
        try:
            final_path = unique_download_path(transfer.name)
            os.replace(transfer.temp_path, str(final_path))
        except OSError:
            self._fail_file_transfer(transfer, "Failed")
            self._send_file_status(sender_id, file_id, "failed", transfer.name, transfer.size, transfer.group_id)
            return
        transfer.status = "received"
        transfer.received_path = str(final_path)
        transfer.progress = 100
        self._update_file_message(transfer.conversation_id, file_id, "received", str(final_path))
        self._send_file_status(sender_id, file_id, "received", transfer.name, transfer.size, transfer.group_id)
        self.contacts.set_preview(transfer.conversation_id, f"📎 {transfer.name}")
        self._notify_conversation(transfer.conversation_id, f"File received: {transfer.name}")
        if transfer.conversation_id == self.selected_device_id:
            self.chat_view.refresh_statuses()

    def _handle_file_status(self, sender_id: str, file_id: str, payload: dict) -> None:
        transfer = self.file_transfers.get(file_id)
        if transfer is None or transfer.direction != "outgoing":
            return
        status = str(payload.get("status", ""))
        if transfer.group_id:
            transfer.acks.add(sender_id)
            transfer.ack_results[sender_id] = status
            terminal = {"received", "failed", "rejected"}
            results = [transfer.ack_results.get(member_id) for member_id in transfer.expected_members]
            if any(result not in terminal for result in results):
                return
            final = "sent" if all(result == "received" for result in results) else "failed"
        else:
            if status in {"accepted", "received"}:
                if status == "received":
                    transfer.status = "sent"
                    self._update_file_message(transfer.conversation_id, file_id, "sent")
                return
            final = "failed" if status in {"failed", "rejected"} else transfer.status
        transfer.status = final
        self._update_file_message(transfer.conversation_id, file_id, final)
        if transfer.conversation_id == self.selected_device_id:
            self.chat_view.refresh_statuses()

    def _send_file_status(self, peer_id: str, file_id: str, status: str, name: str, size: int, group_id: str | None) -> None:
        device = self.devices.get(peer_id)
        if device is None or not device.online or device.is_group:
            return
        payload = {
            "type": "file_status",
            "file_id": file_id,
            "status": status,
            "name": name,
            "size": size,
            "timestamp": time.time(),
        }
        if group_id:
            payload["group_id"] = group_id
        self.messenger.send(device, payload)

    def _update_file_message(self, conversation_id: str, file_id: str, status: str, path: str | None = None) -> None:
        for message in self.histories.get(conversation_id, []):
            if message.msg_id == file_id and message.kind == "file":
                message.file_status = status
                if path is not None:
                    message.file_path = path
                if status == "failed":
                    message.failed = True
                break
        if conversation_id == self.selected_device_id:
            self.chat_view.refresh_statuses()

    def _fail_file_transfer(self, transfer: FileTransfer, status: str = "failed") -> None:
        transfer.status = status
        self._update_file_message(transfer.conversation_id, transfer.file_id, status)
        if transfer.temp_path:
            try:
                os.path.exists(transfer.temp_path) and os.remove(transfer.temp_path)
            except OSError:
                pass

    def _handle_file_progress(self, file_id: str, index: int, total: int) -> None:
        transfer = self.file_transfers.get(file_id)
        if transfer is not None and total:
            transfer.progress = int(index * 100 / total)

    def _expire_file_transfers(self) -> None:
        now = time.time()
        for transfer in list(self.file_transfers.values()):
            if transfer.status in {"pending", "sending", "receiving"} and now - transfer.started_at > FILE_TRANSFER_TIMEOUT_SECONDS:
                self._fail_file_transfer(transfer, "failed")
                if transfer.direction == "outgoing":
                    self._send_file_status(transfer.peer_id or "", transfer.file_id, "failed", transfer.name, transfer.size, transfer.group_id)

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.selected_device_id:
            device_id = self.selected_device_id
            self.unread[device_id] = 0
            self.contacts.set_unread(device_id, 0)
            self._send_read_receipt(device_id)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        QSettings("PulseLAN", "Pulse").setValue("username", self.username)
        self.discovery.stop()
        self.messenger.stop()
        self.tray.hide()
        super().closeEvent(event)