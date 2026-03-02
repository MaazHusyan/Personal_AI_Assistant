"""
File System Watcher - Monitors directory for file changes.

Uses watchdog library for efficient file system monitoring.
Inherits from BaseWatcher for consistent pattern.
"""

import time
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, Callable, Dict
from dataclasses import dataclass, field
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent, FileModifiedEvent

from .base_watcher import BaseWatcher


@dataclass
class FileEvent:
    """Represents a file system event."""
    path: Path
    event_type: str  # created, modified
    timestamp: datetime = field(default_factory=datetime.now)
    content_hash: str = ""
    size: int = 0


class FileChangeHandler(FileSystemEventHandler):
    """Handles file system events for FileWatcher."""
    
    def __init__(
        self,
        watcher: "FileWatcher",
    ):
        super().__init__()
        self.watcher = watcher
        self._file_hashes: Dict[str, str] = {}
    
    def _get_content_hash(self, path: Path) -> str:
        """Calculate hash of file content."""
        try:
            content = path.read_bytes()
            return hashlib.md5(content).hexdigest()
        except Exception:
            return ""
    
    def _should_process(self, path: Path) -> bool:
        """Check if file should be processed."""
        # Skip hidden files and temp files
        if path.name.startswith("."):
            return False
        if path.suffix in [".tmp", ".swp", ".bak", ".crdownload"]:
            return False
        if "node_modules" in str(path):
            return False
        if "__pycache__" in str(path):
            return False
        
        return True
    
    def on_created(self, event):
        """Handle file creation."""
        if event.is_directory:
            return
        
        path = Path(event.src_path)
        if not self._should_process(path):
            return
        
        # Wait briefly to ensure file is fully written
        time.sleep(0.5)
        
        content_hash = self._get_content_hash(path)
        
        # Skip if we've seen this exact content
        if content_hash in self._file_hashes.values():
            self.watcher.logger.debug(f"Duplicate file content: {path}")
            return
        
        self._file_hashes[str(path)] = content_hash
        
        file_event = FileEvent(
            path=path,
            event_type="created",
            content_hash=content_hash,
            size=path.stat().st_size,
        )
        
        self.watcher.logger.info(f"File created: {path}")
        self.watcher._process_file_event(file_event)
    
    def on_modified(self, event):
        """Handle file modification."""
        if event.is_directory:
            return
        
        path = Path(event.src_path)
        if not self._should_process(path):
            return
        
        # Wait briefly
        time.sleep(0.5)
        
        content_hash = self._get_content_hash(path)
        old_hash = self._file_hashes.get(str(path), "")
        
        # Skip if content hasn't actually changed
        if content_hash == old_hash:
            return
        
        self._file_hashes[str(path)] = content_hash
        
        file_event = FileEvent(
            path=path,
            event_type="modified",
            content_hash=content_hash,
            size=path.stat().st_size,
        )
        
        self.watcher.logger.info(f"File modified: {path}")
        self.watcher._process_file_event(file_event)


class FileWatcher(BaseWatcher):
    """
    Watches a directory for file changes.
    
    Usage:
        watcher = FileWatcher(
            vault_path="/path/to/vault",
            watch_dir=Path.home() / "Downloads",
            check_interval=30  # Not used - event driven
        )
        watcher.start()
        
        # Later...
        watcher.stop()
    """
    
    def __init__(
        self,
        vault_path: Path | str,
        watch_dir: Path | str,
        check_interval: int = 30,
        recursive: bool = True,
    ):
        """
        Initialize file watcher.
        
        Args:
            vault_path: Path to Obsidian vault
            watch_dir: Directory to watch for files
            check_interval: Not used (event-driven), kept for API compatibility
            recursive: Watch subdirectories
        """
        super().__init__(vault_path, check_interval)
        
        self.watch_dir = Path(watch_dir)
        self.recursive = recursive
        
        self._observer: Optional[Observer] = None
        self._handler: Optional[FileChangeHandler] = None
        self._pending_events: list[FileEvent] = []
    
    def start(self) -> None:
        """
        Start watching the directory.
        
        Creates watch directory if it doesn't exist.
        """
        if not self.watch_dir.exists():
            self.watch_dir.mkdir(parents=True, exist_ok=True)
            self.logger.info(f"Created watch directory: {self.watch_dir}")
        
        # Create event handler
        self._handler = FileChangeHandler(self)
        
        # Set up observer
        self._observer = Observer()
        self._observer.schedule(
            self._handler,
            str(self.watch_dir),
            recursive=self.recursive,
        )
        self._observer.start()
        
        self._running = True
        self.logger.info(f"File watcher started on: {self.watch_dir}")
    
    def check_for_updates(self) -> list[FileEvent]:
        """
        Check for new file events.
        
        For event-driven watcher, this returns pending events.
        BaseWatcher.run() will process them.
        """
        events = self._pending_events.copy()
        self._pending_events.clear()
        return events
    
    def _process_file_event(self, event: FileEvent) -> None:
        """
        Process a file event immediately (event-driven).
        
        Args:
            event: FileEvent object
        """
        try:
            # Add to pending queue for BaseWatcher processing
            self._pending_events.append(event)
            
            # Also process immediately for responsiveness
            self.create_action_file(event)
            
        except Exception as e:
            self.logger.error(f"Error processing file event: {e}")
    
    def create_action_file(self, event: FileEvent) -> Path:
        """
        Create markdown file for a file system event.
        
        Args:
            event: FileEvent object
            
        Returns:
            Path to created file
        """
        try:
            # Read file content
            content = event.path.read_text(encoding="utf-8", errors="replace")
            
            # Determine destination based on content
            destination = self._route_file(event.path, content)
            
            # Wrap non-markdown files
            if event.path.suffix != ".md":
                content = self._wrap_in_markdown(event.path, content)
            
            # Generate filename
            filename = self.generate_filename(
                prefix="FILE",
                unique_id=event.path.name,
            )
            
            # Create file
            file_path = self.create_markdown_file(
                folder=destination,
                filename=filename,
                content=content,
                metadata={
                    "type": "file_drop",
                    "source_file": event.path.name,
                    "source_path": str(event.path),
                    "imported_at": datetime.now(),
                    "file_type": event.path.suffix,
                    "file_size": event.size,
                    "content_hash": event.content_hash,
                    "processed": False,
                },
            )
            
            self.logger.info(f"File routed to {destination}: {file_path}")
            return file_path
            
        except Exception as e:
            self.logger.error(f"Failed to create action file: {e}")
            raise
    
    def _route_file(self, path: Path, content: str) -> str:
        """
        Determine where to route the file.
        
        Returns: "inbox", "needs_action", or "done"
        """
        content_lower = content.lower()
        
        # Route based on content keywords
        if any(kw in content_lower for kw in ["todo", "action required", "task", "urgent"]):
            return "needs_action"
        
        if any(kw in content_lower for kw in ["completed", "finished", "done", "receipt"]):
            return "done"
        
        # Default to inbox for manual processing
        return "inbox"
    
    def _wrap_in_markdown(self, path: Path, content: str) -> str:
        """Wrap non-markdown content in a markdown file."""
        return f"""# Imported File: {path.name}

**Source**: `{path}`
**Imported**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
**Type**: {path.suffix}
**Size**: {path.stat().st_size} bytes

---

## Content

```{path.suffix.lstrip('.')}
{content}
```

---

## Notes

*File automatically imported by File System Watcher*
"""
    
    def stop(self) -> None:
        """Stop watching and cleanup."""
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
        
        self._running = False
        self.logger.info("File watcher stopped")
    
    def _handle_error(self, error: Exception) -> None:
        """Handle errors with observer restart."""
        self.logger.error(f"Watcher error: {error}")
        
        # Restart observer if it died
        if self._observer and not self._observer.is_alive():
            self.logger.info("Restarting observer...")
            self._observer = Observer()
            self._observer.schedule(
                self._handler,
                str(self.watch_dir),
                recursive=self.recursive,
            )
            self._observer.start()
