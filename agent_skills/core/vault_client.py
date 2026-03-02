"""
Vault Client - Handles all read/write operations to the Obsidian vault.
"""

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional
import frontmatter


class VaultClient:
    """
    Client for interacting with the Obsidian vault.
    
    Provides deterministic read/write operations with traceability.
    """
    
    def __init__(self, config):
        self.config = config
        self._ensure_directories()
    
    def _ensure_directories(self):
        """Ensure all vault directories exist."""
        for path in [
            self.config.inbox_path,
            self.config.needs_action_path,
            self.config.done_path,
        ]:
            path.mkdir(parents=True, exist_ok=True)
    
    def read(self, file_path: Path) -> Optional[str]:
        """
        Read content from a vault file.
        
        Args:
            file_path: Path to the file (absolute or relative to vault)
            
        Returns:
            File content as string, or None if file doesn't exist
        """
        # Resolve relative paths to vault root
        if not file_path.is_absolute():
            file_path = self.config.vault_root / file_path
        
        if not file_path.exists():
            return None
        
        return file_path.read_text(encoding="utf-8")
    
    def read_with_frontmatter(self, file_path: Path) -> Optional[dict]:
        """
        Read a markdown file with YAML frontmatter.
        
        Returns:
            Dict with 'metadata' and 'content' keys
        """
        content = self.read(file_path)
        if content is None:
            return None
        
        post = frontmatter.loads(content)
        return {
            "metadata": dict(post.metadata),
            "content": post.content
        }
    
    def write(self, file_path: Path, content: str, metadata: Optional[dict] = None) -> Path:
        """
        Write content to a vault file with optional frontmatter.
        
        Args:
            file_path: Destination path (relative to vault root)
            content: Markdown content
            metadata: Optional dict for YAML frontmatter
            
        Returns:
            The full path of the written file
        """
        # Resolve relative paths to appropriate folder
        if not file_path.is_absolute():
            # Determine target folder based on path
            if str(file_path).startswith("Inbox/"):
                base = self.config.inbox_path
            elif str(file_path).startswith("Needs_Action/"):
                base = self.config.needs_action_path
            elif str(file_path).startswith("Done/"):
                base = self.config.done_path
            else:
                base = self.config.vault_root
            
            file_path = base / file_path.relative_to(Path(file_path).anchor)
        
        # Ensure parent directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Write with frontmatter if metadata provided
        if metadata:
            post = frontmatter.Post(content)
            post.metadata.update(metadata)
            content = frontmatter.dumps(post)
        
        file_path.write_text(content, encoding="utf-8")
        return file_path
    
    def write_to_inbox(self, filename: str, content: str, metadata: Optional[dict] = None) -> Path:
        """Write a new file to the Inbox folder."""
        file_path = self.config.inbox_path / filename
        return self.write(file_path, content, metadata)
    
    def move_to_needs_action(self, filename: str, content: str, metadata: Optional[dict] = None) -> Path:
        """Write/move a file to Needs_Action folder."""
        file_path = self.config.needs_action_path / filename
        return self.write(file_path, content, metadata)
    
    def move_to_done(self, filename: str, content: str, metadata: Optional[dict] = None) -> Path:
        """Write/move a file to Done folder."""
        file_path = self.config.done_path / filename
        return self.write(file_path, content, metadata)
    
    def generate_unique_id(self, content: str) -> str:
        """Generate a unique ID for content based on hash."""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        content_hash = hashlib.md5(content.encode()).hexdigest()[:8]
        return f"{timestamp}-{content_hash}"
    
    def list_files(self, folder: str) -> list[Path]:
        """List all files in a vault folder."""
        folder_path = getattr(self.config, f"{folder.lower()}_path", None)
        if not folder_path or not folder_path.exists():
            return []
        return [f for f in folder_path.iterdir() if f.is_file()]
    
    def update_dashboard(self, metrics: dict) -> None:
        """Update the Dashboard.md with new metrics."""
        dashboard_path = self.config.vault_root / "Dashboard.md"
        content = self.read(dashboard_path)
        
        if content is None:
            return
        
        # Update metrics section (simplified - in production, parse properly)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Write updated dashboard
        updated_content = content.replace("{{date}}", timestamp)
        self.write(dashboard_path, updated_content)
