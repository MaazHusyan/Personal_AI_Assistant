"""
Test suite for AI Employee Agent Skills.
"""

import pytest
from pathlib import Path
import tempfile
import shutil
import time

from agent_skills.core.config import Config
from agent_skills.core.vault_client import VaultClient
from agent_skills.core.qwen_client import QwenClient
from agent_skills.skills.email_triage import EmailTriageSkill
from agent_skills.skills.document_summarization import DocumentSummarizationSkill
from agent_skills.skills.task_classification import TaskClassificationSkill
from agent_skills.watchers.base_watcher import BaseWatcher
from agent_skills.watchers.file_watcher import FileWatcher, FileEvent


# Concrete implementation for testing BaseWatcher
class MockWatcher(BaseWatcher):
    """Concrete BaseWatcher implementation for testing."""
    
    def __init__(self, vault_path, check_interval=60):
        super().__init__(vault_path, check_interval)
        self._test_items = []
    
    def check_for_updates(self) -> list:
        items = self._test_items.copy()
        self._test_items.clear()
        return items
    
    def create_action_file(self, item) -> Path:
        return self.create_markdown_file(
            folder="inbox",
            filename=f"test_{item['id']}.md",
            content=f"# Test Item {item['id']}",
            metadata={"type": "test", "test_id": item["id"]},
        )
    
    def add_test_item(self, item: dict):
        """Add a test item to be processed."""
        self._test_items.append(item)


@pytest.fixture
def temp_vault():
    """Create a temporary vault for testing."""
    temp_dir = tempfile.mkdtemp()
    vault_path = Path(temp_dir)
    
    # Create folder structure
    (vault_path / "Inbox").mkdir()
    (vault_path / "Needs_Action").mkdir()
    (vault_path / "Done").mkdir()
    
    # Create basic dashboard
    (vault_path / "Dashboard.md").write_text("# Dashboard\n")
    (vault_path / "Company_Handbook.md").write_text("# Handbook\n")
    
    yield vault_path
    
    # Cleanup
    shutil.rmtree(temp_dir)


@pytest.fixture
def temp_watch_dir():
    """Create a temporary watch directory."""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    shutil.rmtree(temp_dir)


@pytest.fixture
def config(temp_vault):
    """Create test configuration."""
    config = Config()
    config.vault_root = temp_vault
    config.__post_init__()  # Re-initialize paths
    return config


@pytest.fixture
def vault_client(config):
    """Create vault client."""
    return VaultClient(config)


# ============== BaseWatcher Tests ==============

class TestBaseWatcher:
    """Test BaseWatcher abstract class and functionality."""
    
    def test_base_watcher_creates_folders(self, temp_vault):
        """Test that BaseWatcher creates all required folders."""
        watcher = MockWatcher(vault_path=temp_vault)
        
        assert watcher.inbox.exists()
        assert watcher.needs_action.exists()
        assert watcher.done.exists()
        assert watcher.pending_approval.exists()
        assert watcher.approved.exists()
        assert watcher.rejected.exists()
    
    def test_base_watcher_filename_generation(self, temp_vault):
        """Test filename generation sanitization."""
        watcher = MockWatcher(vault_path=temp_vault)
        
        filename = watcher.generate_filename(
            prefix="TEST",
            unique_id="file/with:unsafe<chars>",
        )
        
        assert filename.startswith("TEST_")
        assert filename.endswith(".md")
        assert "/" not in filename
        assert ":" not in filename
        assert "<" not in filename
    
    def test_base_watcher_markdown_file_creation(self, temp_vault):
        """Test creating markdown files with frontmatter."""
        watcher = MockWatcher(vault_path=temp_vault)
        
        path = watcher.create_markdown_file(
            folder="inbox",
            filename="test.md",
            content="# Test Content",
            metadata={"type": "test", "count": 42},
        )
        
        assert path.exists()
        content = path.read_text()
        assert "---" in content
        assert "type: test" in content
        assert "count: 42" in content
        assert "# Test Content" in content
    
    def test_base_watcher_duplicate_detection(self, temp_vault):
        """Test duplicate item detection."""
        watcher = MockWatcher(vault_path=temp_vault)
        
        assert not watcher._is_duplicate("item1")
        watcher._mark_processed("item1")
        assert watcher._is_duplicate("item1")
        assert not watcher._is_duplicate("item2")
    
    def test_base_watcher_processed_count_limit(self, temp_vault):
        """Test that processed IDs are limited to prevent memory bloat."""
        watcher = MockWatcher(vault_path=temp_vault)
        
        # Add 1001 items
        for i in range(1001):
            watcher._mark_processed(f"item{i}")
        
        # Should have trimmed to 500
        assert len(watcher._processed_ids) <= 1000
    
    def test_base_watcher_start_stop(self, temp_vault):
        """Test watcher start/stop lifecycle."""
        watcher = MockWatcher(vault_path=temp_vault)
        
        assert not watcher.is_running()
        watcher._running = True  # Simulate running
        assert watcher.is_running()
        watcher.stop()
        assert not watcher.is_running()


# ============== FileWatcher Tests ==============

class TestFileWatcher:
    """Test FileWatcher implementation."""
    
    def test_file_watcher_initialization(self, temp_vault, temp_watch_dir):
        """Test FileWatcher initializes correctly."""
        watcher = FileWatcher(
            vault_path=temp_vault,
            watch_dir=temp_watch_dir,
        )
        
        assert watcher.watch_dir == temp_watch_dir
        assert watcher.is_running() is False
    
    def test_file_watcher_creates_watch_dir(self, temp_vault, temp_watch_dir):
        """Test FileWatcher creates watch directory if missing."""
        import shutil
        shutil.rmtree(temp_watch_dir)
        
        watcher = FileWatcher(
            vault_path=temp_vault,
            watch_dir=temp_watch_dir,
        )
        watcher.start()
        
        assert temp_watch_dir.exists()
        watcher.stop()
    
    def test_file_watcher_routes_by_content(self, temp_vault, temp_watch_dir):
        """Test file routing based on content keywords."""
        watcher = FileWatcher(
            vault_path=temp_vault,
            watch_dir=temp_watch_dir,
        )
        
        # Test needs_action routing
        assert watcher._route_file(temp_watch_dir / "test.txt", "TODO: do this") == "needs_action"
        assert watcher._route_file(temp_watch_dir / "test.txt", "action required") == "needs_action"
        
        # Test done routing
        assert watcher._route_file(temp_watch_dir / "test.txt", "finished work") == "done"
        assert watcher._route_file(temp_watch_dir / "test.txt", "receipt completed") == "done"
        
        # Test default inbox routing
        assert watcher._route_file(temp_watch_dir / "test.txt", "random content") == "inbox"
    
    def test_file_watcher_wraps_non_markdown(self, temp_vault, temp_watch_dir):
        """Test that non-markdown files are wrapped."""
        watcher = FileWatcher(
            vault_path=temp_vault,
            watch_dir=temp_watch_dir,
        )
        
        # Create a test file
        test_file = temp_watch_dir / "test.txt"
        test_file.write_text("Plain text content")
        
        wrapped = watcher._wrap_in_markdown(
            test_file,
            "Plain text content",
        )
        
        assert "# Imported File: test.txt" in wrapped
        assert "```txt" in wrapped
        assert "Plain text content" in wrapped


# ============== Skill Tests (Original) ==============

class TestVaultClient:
    """Test vault read/write operations."""
    
    def test_write_to_inbox(self, vault_client):
        """Test writing a file to inbox."""
        content = "# Test\n\nThis is a test file."
        path = vault_client.write_to_inbox("test.md", content)
        
        assert path.exists()
        assert path.read_text() == content
    
    def test_read_file(self, vault_client):
        """Test reading a file."""
        content = "# Test\n\nContent here."
        vault_client.write_to_inbox("test.md", content)
        
        read_content = vault_client.read(vault_client.config.inbox_path / "test.md")
        assert read_content == content
    
    def test_list_files(self, vault_client):
        """Test listing files in a folder."""
        vault_client.write_to_inbox("file1.md", "content1")
        vault_client.write_to_inbox("file2.md", "content2")
        
        files = vault_client.list_files("inbox")
        assert len(files) == 2


class TestEmailTriageSkill:
    """Test email triage classification."""
    
    def test_urgent_email_classification(self, vault_client):
        """Test classification of urgent email."""
        skill = EmailTriageSkill(vault_client, qwen_client=None)
        
        result = skill.execute(
            subject="URGENT: Server Down",
            body="The production server is down. Need immediate action!",
            sender="ops@company.com",
        )
        
        assert result.success is True
        assert result.output["priority"] == "urgent"
        assert result.confidence > 0.5
    
    def test_newsletter_classification(self, vault_client):
        """Test classification of newsletter."""
        skill = EmailTriageSkill(vault_client, qwen_client=None)
        
        result = skill.execute(
            subject="Weekly Newsletter",
            body="Here are this week's updates...",
            sender="newsletter@company.com",
        )
        
        assert result.success is True
        assert result.output["priority"] == "low"


class TestDocumentSummarizationSkill:
    """Test document summarization."""
    
    def test_long_document_summary(self, vault_client):
        """Test summarizing a long document."""
        skill = DocumentSummarizationSkill(vault_client, qwen_client=None)
        
        long_text = """
        This is the quarterly report. We achieved 150% of our goals.
        Revenue increased by 30%. Customer satisfaction is at all-time high.
        We need to decide on the expansion plan by next week.
        The board meeting is scheduled for Friday.
        """ * 10
        
        result = skill.execute(
            document_text=long_text,
            document_title="Quarterly Report",
        )
        
        assert result.success is True
        assert len(result.output["summary"]) > 0


class TestTaskClassificationSkill:
    """Test task classification."""
    
    def test_engineering_task(self, vault_client):
        """Test classification of engineering task."""
        skill = TaskClassificationSkill(vault_client, qwen_client=None)
        
        result = skill.execute(
            task_description="Implement user authentication with OAuth2",
            context="New feature for the web app",
        )
        
        assert result.success is True
        assert result.output["category"] == "engineering"
    
    def test_meeting_task(self, vault_client):
        """Test classification of meeting task."""
        skill = TaskClassificationSkill(vault_client, qwen_client=None)
        
        result = skill.execute(
            task_description="Schedule team sync meeting for project kickoff",
            context="New project starting next month",
        )
        
        assert result.success is True
        assert result.output["category"] == "meeting"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
