from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from ...models.device import Device
from ...utils.helpers import format_time, initials


class Avatar(QLabel):
    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.name = name
        self.setFixedSize(42, 42)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = ["#007AFF", "#5E5CE6", "#BF5AF2", "#FF375F", "#FF9F0A", "#30D158", "#64D2FF"]
        color = QColor(palette[sum(ord(ch) for ch in self.name) % len(palette)])
        path = QPainterPath()
        path.addEllipse(0, 0, self.width(), self.height())
        painter.fillPath(path, color)
        painter.setPen(QColor("white"))
        font = painter.font()
        font.setBold(True)
        font.setPointSize(12)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, initials(self.name))
        painter.end()


class ContactItemWidget(QWidget):
    def __init__(self, device: Device, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.device = device
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 8, 9, 8)
        layout.setSpacing(10)

        self.avatar = Avatar(device.display_name)
        layout.addWidget(self.avatar)

        center = QVBoxLayout()
        center.setSpacing(3)
        self.name_label = QLabel(device.display_name)
        self.name_label.setObjectName("contactName")
        self.preview_label = QLabel("Group" if device.is_group else "Available on LAN")
        self.preview_label.setObjectName("contactPreview")
        center.addWidget(self.name_label)
        center.addWidget(self.preview_label)
        layout.addLayout(center, 1)

        right = QVBoxLayout()
        right.setSpacing(5)
        top = QHBoxLayout()
        top.addStretch(1)
        self.time_label = QLabel(format_time(device.last_seen))
        self.time_label.setObjectName("contactTime")
        top.addWidget(self.time_label)
        right.addLayout(top)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.unread_label = QLabel("")
        self.unread_label.setObjectName("unreadBadge")
        self.unread_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.unread_label.hide()
        bottom.addWidget(self.unread_label)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(10, 10)
        self._set_online(device.online)
        bottom.addWidget(self.status_dot)
        right.addLayout(bottom)
        layout.addLayout(right)

    def update_device(self, device: Device) -> None:
        self.device = device
        self.name_label.setText(device.display_name)
        self.avatar.name = device.display_name
        self.avatar.update()
        self.time_label.setText(format_time(device.last_seen))
        self._set_online(device.online)

    def set_preview(self, text: str) -> None:
        self.preview_label.setText(text or "Available on LAN")

    def set_unread(self, count: int) -> None:
        self.unread_label.setText(str(count))
        self.unread_label.setVisible(count > 0)


    def set_selected(self, selected: bool) -> None:
        value = "true" if selected else "false"
        for label in (self.name_label, self.preview_label, self.time_label):
            label.setProperty("selected", value)
            label.style().unpolish(label)
            label.style().polish(label)

    def _set_online(self, online: bool) -> None:
        color = "#30D158" if online else "#8E8E93"
        self.status_dot.setStyleSheet(f"background: {color}; border-radius: 5px;")


class ContactListItem(QListWidgetItem):
    """Invisible item model used only for identity and alphabetical ordering."""

    def __lt__(self, other: QListWidgetItem) -> bool:
        left = str(self.data(Qt.ItemDataRole.UserRole + 1) or "").lower()
        right = str(other.data(Qt.ItemDataRole.UserRole + 1) or "").lower()
        return left < right


class ContactList(QListWidget):
    contact_selected = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("contactList")
        self.setSpacing(2)
        self.setUniformItemSizes(False)
        self.itemClicked.connect(self._emit_selection)
        self.currentItemChanged.connect(lambda current, previous: self._update_selection_styles())
        self._widgets: dict[str, ContactItemWidget] = {}

    def upsert_device(self, device: Device) -> None:
        item = self._item_for(device.device_id)
        if item is None:
            item = ContactListItem()
            item.setData(Qt.ItemDataRole.UserRole, device.device_id)
            item.setData(Qt.ItemDataRole.UserRole + 1, device.display_name)
            widget = ContactItemWidget(device)
            item.setSizeHint(QSize(260, 70))
            self.addItem(item)
            self.setItemWidget(item, widget)
            self._widgets[device.device_id] = widget
        else:
            widget = self._widgets[device.device_id]
            widget.update_device(device)
            item.setData(Qt.ItemDataRole.UserRole + 1, device.display_name)
        self.sortItems(Qt.SortOrder.AscendingOrder)

    def refresh_device(self, device: Device) -> None:
        widget = self._widgets.get(device.device_id)
        if widget:
            widget.update_device(device)

    def set_preview(self, device_id: str, text: str) -> None:
        if widget := self._widgets.get(device_id):
            widget.set_preview(text)

    def set_unread(self, device_id: str, count: int) -> None:
        if widget := self._widgets.get(device_id):
            widget.set_unread(count)

    def select_device(self, device_id: str) -> None:
        item = self._item_for(device_id)
        if item:
            self.setCurrentItem(item)

    def filter_text(self, text: str) -> None:
        query = text.strip().lower()
        for index in range(self.count()):
            item = self.item(index)
            device_id = item.data(Qt.ItemDataRole.UserRole)
            widget = self._widgets.get(device_id)
            haystack = f"{widget.device.username} {widget.device.hostname}".lower() if widget else ""
            item.setHidden(bool(query) and query not in haystack)

    def _item_for(self, device_id: str) -> QListWidgetItem | None:
        for index in range(self.count()):
            item = self.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == device_id:
                return item
        return None

    def _update_selection_styles(self) -> None:
        for index in range(self.count()):
            item = self.item(index)
            device_id = item.data(Qt.ItemDataRole.UserRole)
            if widget := self._widgets.get(device_id):
                widget.set_selected(item.isSelected())

    def _emit_selection(self, item: QListWidgetItem) -> None:
        device_id = item.data(Qt.ItemDataRole.UserRole)
        if device_id:
            self.contact_selected.emit(device_id)