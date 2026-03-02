"""
Base Watcher - Abstract base class for all watchers.

Provides consistent pattern for monitoring inputs and creating action files.
"""

from abc import ABC, abstractmethod
from pathlib import Path
import logging
import time
from typing import Any, Optional
from datetime import datetime


class BaseWatcher(ABC):
    """
    Abstract base class for all watchers.
    
    All watchers follow this pattern:
    1. check_for_updates() - Poll or detect new items
    2. create_action_file() - Write markdown file to vault
    3. run() - Continuous loop with error handling
    
    Usage:
        class MyWatcher(BaseWatcher):
            def check_for_updates(self) -> list:
                # Return list of new items
                pass
            
            def create_action_file(self, item) -> Path:
                # Create markdown file in vault
                pass
        
        watcher = MyWatcher(vault_path="/path/to/vault")
        watcher.run()
    """
    
    def __init__(
        self,
        vault_path: Path | str,
        check_interval: int = 60,
        max_retries: int = 3,
        retry_delay: int = 5,
    ):
        """
        Initialize base watcher.
        
        Args:
            vault_path: Path to Obsidian vault root
            check_interval: Seconds between checks
            max_retries: Max retries on error before continuing
            retry_delay: Seconds between retries
        """
        self.vault_path = Path(vault_path)
        self.check_interval = check_interval
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        
        # Vault folders
        self.inbox = self.vault_path / "Inbox"
        self.needs_action = self.vault_path / "Needs_Action"
        self.done = self.vault_path / "Done"
        self.pending_approval = self.vault_path / "Pending_Approval"
        self.approved = self.vault_path / "Approved"
        self.rejected = self.vault_path / "Rejected"
        
        # Ensure all folders exist
        self._ensure_folders()
        
        # Logging
        self.logger = logging.getLogger(self.__class__.__name__)
        self._setup_logging()
        
        # State
        self._running = False
        self._processed_ids: set = set()
        self._last_check: Optional[datetime] = None
    
    def _ensure_folders(self) -> None:
        """Ensure all required vault folders exist."""
        for folder in [
            self.inbox,
            self.needs_action,
            self.done,
            self.pending_approval,
            self.approved,
            self.rejected,
        ]:
            folder.mkdir(parents=True, exist_ok=True)
    
    def _setup_logging(self) -> None:
        """Set up logging with consistent format."""
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
                )
            )
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)
    
    @abstractmethod
    def check_for_updates(self) -> list[Any]:
        """
        Check for new items to process.
        
        Returns:
            List of new items (type depends on watcher)
            
        Example:
            - GmailWatcher: List of email message dicts
            - FileWatcher: List of FileEvent objects
            - WhatsAppWatcher: List of message dicts
        """
        pass
    
    @abstractmethod
    def create_action_file(self, item: Any) -> Path:
        """
        Create a markdown action file for an item.
        
        Args:
            item: Item from check_for_updates()
            
        Returns:
            Path to created file
            
        Example:
            File should include YAML frontmatter:
            ---
            type: email|file|message
            source: <origin>
            created: <timestamp>
            status: pending
            ---
        """
        pass
    
    def run(self) -> None:
        """
        Start the watcher main loop.
        
        Runs continuously until stop() is called.
        Each iteration:
        1. Check for new items
        2. Create action files for each item
        3. Sleep for check_interval
        """
        self._running = True
        self.logger.info(
            f"Starting {self.__class__.__name__} "
            f"(interval: {self.check_interval}s)"
        )
        
        while self._running:
            try:
                items = self.check_for_updates()
                
                if items:
                    self.logger.info(f"Found {len(items)} new item(s)")
                
                for item in items:
                    try:
                        file_path = self.create_action_file(item)
                        self.logger.debug(f"Created action file: {file_path}")
                    except Exception as e:
                        self.logger.error(f"Failed to create action file: {e}")
                
                self._last_check = datetime.now()
                
            except Exception as e:
                self.logger.error(f"Error in watcher loop: {e}")
                self._handle_error(e)
            
            time.sleep(self.check_interval)
    
    def stop(self) -> None:
        """Stop the watcher gracefully."""
        self.logger.info(f"Stopping {self.__class__.__name__}")
        self._running = False
    
    def is_running(self) -> bool:
        """Check if watcher is currently running."""
        return self._running
    
    def _handle_error(self, error: Exception) -> None:
        """
        Handle errors with retry logic.
        
        Override this method for custom error handling.
        """
        # Default: log and continue
        pass
    
    def _is_duplicate(self, item_id: str) -> bool:
        """Check if item was already processed."""
        if item_id in self._processed_ids:
            self.logger.debug(f"Duplicate item detected: {item_id}")
            return True
        return False
    
    def _mark_processed(self, item_id: str) -> None:
        """Mark an item as processed."""
        self._processed_ids.add(item_id)
        
        # Limit memory usage
        if len(self._processed_ids) > 1000:
            # Remove oldest 500
            self._processed_ids = set(list(self._processed_ids)[500:])
    
    def generate_filename(
        self,
        prefix: str,
        unique_id: str,
        extension: str = ".md",
    ) -> str:
        """
        Generate a safe, unique filename.
        
        Args:
            prefix: File type prefix (e.g., "EMAIL", "FILE")
            unique_id: Unique identifier (timestamp, hash, etc.)
            extension: File extension
            
        Returns:
            Safe filename string
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Sanitize unique_id (remove unsafe characters)
        safe_id = "".join(
            c for c in unique_id[:50]
            if c.isalnum() or c in "._- "
        ).strip()
        
        return f"{prefix}_{timestamp}_{safe_id}{extension}"
    
    def create_markdown_file(
        self,
        folder: str,
        filename: str,
        content: str,
        metadata: dict | None = None,
    ) -> Path:
        """
        Create a markdown file with optional frontmatter.
        
        Args:
            folder: Target folder name ("inbox", "needs_action", etc.)
            filename: Filename (without path)
            content: Markdown content
            metadata: Optional dict for YAML frontmatter
            
        Returns:
            Path to created file
        """
        # Get folder path
        folder_path = getattr(self, folder, self.inbox)
        file_path = folder_path / filename
        
        # Add frontmatter if metadata provided
        if metadata:
            frontmatter = "---\n"
            for key, value in metadata.items():
                if isinstance(value, datetime):
                    value = value.isoformat()
                elif isinstance(value, bool):
                    value = str(value).lower()
                frontmatter += f"{key}: {value}\n"
            frontmatter += "---\n\n"
            content = frontmatter + content
        
        # Write file
        file_path.write_text(content, encoding="utf-8")
        return file_path
    
    def get_last_check(self) -> Optional[datetime]:
        """Get timestamp of last successful check."""
        return self._last_check
    
    def get_processed_count(self) -> int:
        """Get number of items processed this session."""
        return len(self._processed_ids)
