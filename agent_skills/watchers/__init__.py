"""Watchers package - Monitors inputs and creates action files."""

from .base_watcher import BaseWatcher
from .gmail_watcher import GmailWatcher, EmailMessage
from .file_watcher import FileWatcher, FileEvent, FileChangeHandler

__all__ = [
    "BaseWatcher",
    "GmailWatcher",
    "EmailMessage",
    "FileWatcher",
    "FileEvent",
    "FileChangeHandler",
]
