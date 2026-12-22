from __future__ import annotations
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QLineEdit,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...models.device import Device

class GroupCreateDialog(QDialog):

    def __init__(self, devices: list[Device], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTutle("New Group")
        self.resize(420,420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        layout.addWidget(QLabel("Group name"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Family, Team, Lab...")
        self.name_edit.setObjectName("messageInput")
        layout.addWidget(self.name_edit)

        layout.addWidget(QLabel("Members"))
        self.member_list = QListWidget()
        self.member_list.setObjectName("contactList")
        candidates = [device for device in devices if device.online and not device.is_group]
        for device in sorted(candidates, key=lambda item: item.display_name.lower()):
            item = QListWidgetItem(f"{device.display_name}  ·  {device.hostname}")
            item.setData(Qt.ItemDataRole.UserRole, device.device_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.member_list.addItem(item)
        layout.addWidget(self.member_list, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_device_ids(self) -> list[str]:
        ids: list[str] = []
        for index in range(self.member_list.count()):
            item = self.member_list.item(index)
            if item.checkState() == Qt.CheckState.Checked:
                device_id = item.data(Qt.ItemDataRole.UserRole)
                if device_id:
                    ids.append(str(device_id))
        return ids