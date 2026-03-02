"""
Configuration for AI Employee Agent Skills.
"""

import os
from pathlib import Path
from dataclasses import dataclass


@dataclass
class Config:
    """Centralized configuration for the AI Employee system."""
    
    # Vault paths
    vault_root: Path = Path(__file__).parent.parent.parent / "ObsidianVault"
    inbox_path: Path = None
    needs_action_path: Path = None
    done_path: Path = None
    
    # Qwen API configuration
    qwen_api_key: str = None
    qwen_api_url: str = "http://localhost:11434"  # Ollama default
    qwen_model: str = "qwen2.5:7b"
    
    # Gmail configuration
    gmail_enabled: bool = False
    gmail_poll_interval: int = 60  # seconds
    
    # File watcher configuration
    watch_enabled: bool = True
    watch_poll_interval: int = 30  # seconds
    
    def __post_init__(self):
        """Initialize derived paths and load environment variables."""
        self.inbox_path = self.vault_root / "Inbox"
        self.needs_action_path = self.vault_root / "Needs_Action"
        self.done_path = self.vault_root / "Done"
        
        # Load from environment if available
        self.qwen_api_key = os.getenv("QWEN_API_KEY", self.qwen_api_key)
        self.qwen_api_url = os.getenv("QWEN_API_URL", self.qwen_api_url)
        self.qwen_model = os.getenv("QWEN_MODEL", self.qwen_model)
        self.gmail_enabled = os.getenv("GMAIL_ENABLED", "false").lower() == "true"
        
        # Ensure vault directories exist
        for path in [self.inbox_path, self.needs_action_path, self.done_path]:
            path.mkdir(parents=True, exist_ok=True)
    
    def validate(self) -> bool:
        """Validate configuration is complete."""
        if not self.vault_root.exists():
            raise ValueError(f"Vault root does not exist: {self.vault_root}")
        return True
