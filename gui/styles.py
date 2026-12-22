from __future__ import annotations


def is_dark_mode() -> bool:
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QGuiApplication

    hints = QGuiApplication.styleHints()
    if hasattr(hints, "colorScheme"):
        return hints.colorScheme() == Qt.ColorScheme.Dark
    return False


def stylesheet(dark: bool) -> str:
    if dark:
        return """
        QWidget { background: #1C1C1E; color: #F5F5F7; font-size: 14px; }
        QMainWindow, QDialog { background: #1C1C1E; }
        #sidebar { background: #242426; border-right: 1px solid #343437; }
        #sidebarHeader { color: #F5F5F7; font-size: 22px; font-weight: 700; }
        #searchInput, #messageInput, QLineEdit { background: #2C2C2E; color: #F5F5F7; border: 1px solid #3A3A3D; border-radius: 10px; padding: 9px 12px; selection-background-color: #007AFF; }
        #searchInput:focus, #messageInput:focus, QLineEdit:focus { border: 1px solid #007AFF; }
        #contactList { background: transparent; border: none; outline: none; padding: 4px; }
        #contactList::item { border-radius: 12px; min-height: 62px; margin: 2px 4px; }
        #contactList::item:selected { background: #0A84FF; }
        #contactList::item:hover:!selected { background: #303032; }
        #contactName { font-size: 15px; font-weight: 600; color: #F5F5F7; background: transparent; }
        #contactPreview { font-size: 12px; color: #8E8E93; background: transparent; }
        #contactTime { font-size: 11px; color: #8E8E93; background: transparent; }
        #contactName[selected="true"] { color: white; }
        #contactPreview[selected="true"], #contactTime[selected="true"] { color: rgba(255,255,255,0.78); }
        #unreadBadge { background: #007AFF; color: white; border-radius: 9px; min-width: 18px; min-height: 18px; max-width: 18px; max-height: 18px; font-size: 10px; font-weight: 700; }
        #chatHeader { background: rgba(28,28,30,0.96); border-bottom: 1px solid #343437; }
        #chatTitle { font-size: 16px; font-weight: 700; }
        #chatSubtitle, #typingLabel { color: #8E8E93; font-size: 12px; }
        #typingLabel { font-style: italic; padding: 2px 22px; }
        #chatScroll { background: #1C1C1E; border: none; }
        #chatContainer { background: #1C1C1E; }
        #composer { background: #242426; border-top: 1px solid #343437; }
        #sendButton { background: #007AFF; color: white; border: none; border-radius: 17px; min-width: 34px; min-height: 34px; max-width: 34px; max-height: 34px; font-size: 17px; font-weight: 700; }
        #sendButton:hover { background: #0A84FF; }
        #sendButton:pressed { background: #0067D1; }
        #sendButton:disabled { background: #454548; color: #8E8E93; }
        #iconButton { background: transparent; border: none; border-radius: 16px; min-width: 32px; min-height: 32px; color: #8E8E93; font-size: 17px; }
        #iconButton:hover { background: #3A3A3D; color: #F5F5F7; }
        #newGroupButton { background: #2C2C2E; color: #F5F5F7; border: 1px solid #3A3A3D; border-radius: 10px; padding: 8px 12px; font-weight: 600; }
        #newGroupButton:hover { background: #3A3A3D; }
        #fileOpenButton { background: transparent; color: #0A84FF; border: 1px solid #0A84FF; border-radius: 8px; padding: 4px 10px; font-size: 11px; }
        #emptyState { color: #8E8E93; font-size: 17px; }
        QScrollBar:vertical { background: transparent; width: 9px; margin: 3px; }
        QScrollBar::handle:vertical { background: #555559; border-radius: 4px; min-height: 24px; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
        QMenu { background: #2C2C2E; color: #F5F5F7; border: 1px solid #454548; border-radius: 10px; padding: 5px; }
        QMenu::item { border-radius: 6px; padding: 7px 24px 7px 12px; }
        QMenu::item:selected { background: #007AFF; }
        QToolTip { background: #2C2C2E; color: white; border: 1px solid #454548; padding: 5px; }
        """
    return """
    QWidget { background: #FFFFFF; color: #1D1D1F; font-size: 14px; }
    QMainWindow, QDialog { background: #FFFFFF; }
    #sidebar { background: #F5F5F7; border-right: 1px solid #D8D8DC; }
    #sidebarHeader { color: #1D1D1F; font-size: 22px; font-weight: 700; }
    #searchInput, #messageInput, QLineEdit { background: #FFFFFF; color: #1D1D1F; border: 1px solid #D8D8DC; border-radius: 10px; padding: 9px 12px; selection-background-color: #007AFF; }
    #searchInput:focus, #messageInput:focus, QLineEdit:focus { border: 1px solid #007AFF; }
    #contactList { background: transparent; border: none; outline: none; padding: 4px; }
    #contactList::item { border-radius: 12px; min-height: 62px; margin: 2px 4px; }
    #contactList::item:selected { background: #007AFF; }
    #contactList::item:hover:!selected { background: #E9E9EB; }
    #contactName { font-size: 15px; font-weight: 600; color: #1D1D1F; background: transparent; }
    #contactPreview { font-size: 12px; color: #8E8E93; background: transparent; }
    #contactTime { font-size: 11px; color: #8E8E93; background: transparent; }
    #contactName[selected="true"] { color: white; }
    #contactPreview[selected="true"], #contactTime[selected="true"] { color: rgba(255,255,255,0.78); }
    #unreadBadge { background: #007AFF; color: white; border-radius: 9px; min-width: 18px; min-height: 18px; max-width: 18px; max-height: 18px; font-size: 10px; font-weight: 700; }
    #chatHeader { background: rgba(255,255,255,0.96); border-bottom: 1px solid #E5E5EA; }
    #chatTitle { font-size: 16px; font-weight: 700; }
    #chatSubtitle, #typingLabel { color: #8E8E93; font-size: 12px; }
    #typingLabel { font-style: italic; padding: 2px 22px; }
    #chatScroll { background: #FFFFFF; border: none; }
    #chatContainer { background: #FFFFFF; }
    #composer { background: #F5F5F7; border-top: 1px solid #E5E5EA; }
    #sendButton { background: #007AFF; color: white; border: none; border-radius: 17px; min-width: 34px; min-height: 34px; max-width: 34px; max-height: 34px; font-size: 17px; font-weight: 700; }
    #sendButton:hover { background: #0A84FF; }
    #sendButton:pressed { background: #0067D1; }
    #sendButton:disabled { background: #D8D8DC; color: #8E8E93; }
    #iconButton { background: transparent; border: none; border-radius: 16px; min-width: 32px; min-height: 32px; color: #6E6E73; font-size: 17px; }
    #iconButton:hover { background: #E9E9EB; color: #1D1D1F; }
    #newGroupButton { background: #FFFFFF; color: #1D1D1F; border: 1px solid #D8D8DC; border-radius: 10px; padding: 8px 12px; font-weight: 600; }
    #newGroupButton:hover { background: #E9E9EB; }
    #fileOpenButton { background: transparent; color: #007AFF; border: 1px solid #007AFF; border-radius: 8px; padding: 4px 10px; font-size: 11px; }
    #emptyState { color: #8E8E93; font-size: 17px; }
    QScrollBar:vertical { background: transparent; width: 9px; margin: 3px; }
    QScrollBar::handle:vertical { background: #C7C7CC; border-radius: 4px; min-height: 24px; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QMenu { background: #FFFFFF; color: #1D1D1F; border: 1px solid #D8D8DC; border-radius: 10px; padding: 5px; }
    QMenu::item { border-radius: 6px; padding: 7px 24px 7px 12px; }
    QMenu::item:selected { background: #007AFF; color: white; }
    QToolTip { background: white; color: #1D1D1F; border: 1px solid #D8D8DC; padding: 5px; }
    """