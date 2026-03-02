"""
Test suite for BusinessHandover.
"""

import pytest
from pathlib import Path
import tempfile
import shutil
from datetime import datetime, timedelta

from agent_skills.core.business_handover import BusinessHandover, WeeklyBriefing


@pytest.fixture
def temp_vault():
    """Create a temporary vault for testing."""
    temp_dir = tempfile.mkdtemp()
    vault_path = Path(temp_dir)
    
    # Create folder structure
    (vault_path / "Inbox").mkdir()
    (vault_path / "Needs_Action").mkdir()
    (vault_path / "Done").mkdir()
    (vault_path / "Pending_Approval").mkdir()
    
    yield vault_path
    
    # Cleanup
    shutil.rmtree(temp_dir)


@pytest.fixture
def handover(temp_vault):
    """Create BusinessHandover instance."""
    return BusinessHandover(vault_path=temp_vault)


class TestWeeklyBriefing:
    """Test WeeklyBriefing data class."""
    
    def test_briefing_creation(self):
        """Test creating a WeeklyBriefing."""
        now = datetime.now()
        briefing = WeeklyBriefing(
            week_start=now - timedelta(days=7),
            week_end=now,
            generated_at=now,
        )
        
        assert briefing.week_start < briefing.week_end
        assert briefing.revenue == {}
        assert briefing.tasks_completed == []
        assert briefing.bottlenecks == []
        assert briefing.suggestions == []
    
    def test_briefing_to_markdown(self):
        """Test converting briefing to markdown."""
        now = datetime.now()
        briefing = WeeklyBriefing(
            week_start=now - timedelta(days=7),
            week_end=now,
            generated_at=now,
            revenue={"total": 1500.00, "transactions": 3},
            tasks_completed=[
                {"title": "Task 1", "category": "Engineering"},
                {"title": "Task 2", "category": "Engineering"},
                {"title": "Task 3", "category": "Marketing"},
            ],
            bottlenecks=["Backlog building up"],
            suggestions=["Review pending approvals"],
            metrics={"tasks_completed": 3},
        )
        
        content = briefing.to_markdown()
        
        assert "# 📊 Weekly CEO Briefing" in content
        assert "💰 Revenue Summary" in content
        assert "$1,500.00" in content
        assert "✅ Tasks Completed" in content
        assert "Engineering" in content
        assert "Marketing" in content
        assert "🚧 Bottlenecks Identified" in content
        assert "Backlog building up" in content
        assert "💡 Proactive Suggestions" in content
        assert "Review pending approvals" in content
        assert "📈 Key Metrics" in content
    
    def test_briefing_empty_data(self):
        """Test briefing with no data."""
        now = datetime.now()
        briefing = WeeklyBriefing(
            week_start=now - timedelta(days=7),
            week_end=now,
            generated_at=now,
        )
        
        content = briefing.to_markdown()
        
        assert "*No revenue data available*" in content
        assert "*No tasks completed this week*" in content
        assert "*No bottlenecks identified*" in content
        assert "*No suggestions at this time*" in content
        assert "*No metrics tracked*" in content


class TestBusinessHandover:
    """Test BusinessHandover functionality."""
    
    def test_business_handover_creates_folder(self, temp_vault):
        """Test that BusinessHandover creates briefing folder."""
        handover = BusinessHandover(vault_path=temp_vault)
        
        assert handover.briefing_folder.exists()
    
    def test_generate_weekly_briefing(self, handover):
        """Test generating a weekly briefing."""
        briefing = handover.generate_weekly_briefing()
        
        assert briefing.week_start <= datetime.now()
        assert briefing.week_end <= datetime.now()
        assert briefing.generated_at <= datetime.now()
        assert isinstance(briefing.revenue, dict)
        assert isinstance(briefing.tasks_completed, list)
        assert isinstance(briefing.bottlenecks, list)
        assert isinstance(briefing.suggestions, list)
        assert isinstance(briefing.metrics, dict)
    
    def test_generate_briefing_custom_dates(self, handover):
        """Test generating briefing with custom date range."""
        week_start = datetime.now() - timedelta(days=14)
        week_end = datetime.now() - timedelta(days=7)
        
        briefing = handover.generate_weekly_briefing(
            week_start=week_start,
            week_end=week_end,
        )
        
        assert briefing.week_start.date() == week_start.date()
        assert briefing.week_end.date() == week_end.date()
    
    def test_save_briefing(self, handover):
        """Test saving briefing to file."""
        briefing = handover.generate_weekly_briefing()
        file_path = handover.save_briefing(briefing)
        
        assert file_path.exists()
        assert file_path.parent == handover.briefing_folder
        assert file_path.suffix == ".md"
        assert "Weekly_Briefing" in file_path.name
        
        # Verify content
        content = file_path.read_text()
        assert "# 📊 Weekly CEO Briefing" in content
    
    def test_save_briefing_custom_filename(self, handover):
        """Test saving briefing with custom filename."""
        briefing = handover.generate_weekly_briefing()
        file_path = handover.save_briefing(
            briefing,
            filename="Custom_Briefing.md",
        )
        
        assert file_path.name == "Custom_Briefing.md"
    
    def test_generate_and_save(self, handover):
        """Test generate and save in one call."""
        briefing = handover.generate_and_save()
        
        assert briefing.file_path.exists()
        # Note: Can't compare two calls as they may have same filename
        assert briefing.file_path == handover.save_briefing(briefing)
    
    def test_get_briefing_history(self, handover):
        """Test retrieving briefing history."""
        # Generate briefings with different date ranges to get unique filenames
        now = datetime.now()
        handover.generate_and_save(
            week_start=now - timedelta(days=7),
            week_end=now,
        )
        handover.generate_and_save(
            week_start=now - timedelta(days=14),
            week_end=now - timedelta(days=7),
        )
        handover.generate_and_save(
            week_start=now - timedelta(days=21),
            week_end=now - timedelta(days=14),
        )
        
        history = handover.get_briefing_history()
        
        assert len(history) == 3
        assert all(f.exists() for f in history)
        # Most recent first
        assert history[0] >= history[1] >= history[2]
    
    def test_revenue_analysis_with_transactions(self, temp_vault):
        """Test revenue analysis from transaction file."""
        # Create a transaction file
        transactions_file = temp_vault / "Bank_Transactions.md"
        transactions_file.write_text("""---
type: transactions
---

# Bank Transactions

## 2026-02-20
- Payment received: $500.00
- Payment received: $250.00

## 2026-02-21
- Payment received: $1,000.00
""")
        
        handover = BusinessHandover(vault_path=temp_vault)
        week_start = datetime.now() - timedelta(days=7)
        
        revenue = handover._analyze_revenue(week_start, datetime.now())
        
        assert revenue["total"] > 0
        assert revenue["transactions"] > 0
    
    def test_completed_tasks_analysis(self, temp_vault):
        """Test completed tasks analysis."""
        # Create completed task files
        done_folder = temp_vault / "Done"
        done_folder.mkdir(exist_ok=True)
        
        task_file = done_folder / "completed_task.md"
        task_file.write_text(f"""---
type: task
task_id: test_task_001
task_category: Engineering
completed_at: {datetime.now().isoformat()}
---

# Completed Task
""")
        
        handover = BusinessHandover(vault_path=temp_vault)
        week_start = datetime.now() - timedelta(days=7)
        
        tasks = handover._analyze_completed_tasks(week_start, datetime.now())
        
        assert len(tasks) > 0
        assert tasks[0]["title"] == "test_task_001"
        assert tasks[0]["category"] == "Engineering"
    
    def test_bottleneck_detection_pending_approvals(self, temp_vault):
        """Test bottleneck detection for pending approvals."""
        # Create many pending approval files
        pending_folder = temp_vault / "Pending_Approval"
        pending_folder.mkdir(exist_ok=True)
        
        for i in range(10):
            (pending_folder / f"approval_{i}.md").write_text(f"# Approval {i}")
        
        handover = BusinessHandover(vault_path=temp_vault)
        tasks = []
        
        bottlenecks = handover._detect_bottlenecks(tasks)
        
        assert any("approval" in b.lower() for b in bottlenecks)
    
    def test_bottleneck_detection_needs_action(self, temp_vault):
        """Test bottleneck detection for Needs_Action backlog."""
        # Create many Needs_Action files
        needs_action = temp_vault / "Needs_Action"
        needs_action.mkdir(exist_ok=True)
        
        for i in range(15):
            (needs_action / f"action_{i}.md").write_text(f"# Action {i}")
        
        handover = BusinessHandover(vault_path=temp_vault)
        tasks = []
        
        bottlenecks = handover._detect_bottlenecks(tasks)
        
        assert any("Needs_Action" in b or "backlog" in b.lower() for b in bottlenecks)
    
    def test_bottleneck_detection_inbox(self, temp_vault):
        """Test bottleneck detection for inbox backlog."""
        # Create many inbox files
        inbox = temp_vault / "Inbox"
        inbox.mkdir(exist_ok=True)
        
        for i in range(25):
            (inbox / f"item_{i}.md").write_text(f"# Item {i}")
        
        handover = BusinessHandover(vault_path=temp_vault)
        tasks = []
        
        bottlenecks = handover._detect_bottlenecks(tasks)
        
        assert any("Inbox" in b or "processing" in b.lower() for b in bottlenecks)
    
    def test_suggestions_no_revenue(self, handover):
        """Test suggestions when no revenue."""
        suggestions = handover._generate_suggestions(
            revenue={"total": 0},
            tasks=[],
            bottlenecks=[],
        )
        
        assert any("revenue" in s.lower() or "invoices" in s.lower() for s in suggestions)
    
    def test_suggestions_low_revenue(self, handover):
        """Test suggestions when low revenue."""
        suggestions = handover._generate_suggestions(
            revenue={"total": 50},
            tasks=[],
            bottlenecks=[],
        )
        
        assert any("revenue" in s.lower() or "leads" in s.lower() for s in suggestions)
    
    def test_suggestions_no_tasks(self, handover):
        """Test suggestions when no tasks completed."""
        suggestions = handover._generate_suggestions(
            revenue={"total": 1000},
            tasks=[],
            bottlenecks=[],
        )
        
        assert any("tasks" in s.lower() or "completed" in s.lower() for s in suggestions)
    
    def test_suggestions_many_bottlenecks(self, handover):
        """Test suggestions when many bottlenecks."""
        suggestions = handover._generate_suggestions(
            revenue={"total": 1000},
            tasks=[{"title": "Task 1"}] * 5,
            bottlenecks=["b1", "b2", "b3", "b4"],
        )
        
        assert any("bottleneck" in s.lower() or "process" in s.lower() for s in suggestions)
    
    def test_metrics_calculation(self, handover):
        """Test metrics calculation."""
        tasks = [
            {"category": "Engineering"},
            {"category": "Engineering"},
            {"category": "Marketing"},
            {"category": "Engineering"},
        ]
        revenue = {"total": 1500.00, "transactions": 3}
        
        metrics = handover._calculate_metrics(tasks, revenue)
        
        assert metrics["tasks_completed"] == 4
        assert metrics["avg_tasks_per_day"] > 0
        assert "top_category" in metrics
        assert metrics["revenue_total"] == "$1,500.00"
    
    def test_metrics_empty_data(self, handover):
        """Test metrics with empty data."""
        metrics = handover._calculate_metrics([], {"total": 0})
        
        assert metrics["tasks_completed"] == 0
        assert metrics["avg_tasks_per_day"] == 0
    
    def test_parse_frontmatter(self, handover):
        """Test parsing YAML frontmatter."""
        content = """---
type: test
key: value
number: 42
---

# Content
"""
        metadata = handover._parse_frontmatter(content)
        
        assert metadata is not None
        assert metadata["type"] == "test"
        assert metadata["key"] == "value"
        assert metadata["number"] == "42"
    
    def test_parse_frontmatter_invalid(self, handover):
        """Test parsing invalid frontmatter."""
        content = "# No frontmatter here"
        
        metadata = handover._parse_frontmatter(content)
        
        assert metadata is None
    
    def test_briefing_file_path_set(self, handover):
        """Test that briefing file_path is set after save."""
        briefing = handover.generate_weekly_briefing()
        
        assert briefing.file_path is None
        
        handover.save_briefing(briefing)
        
        assert briefing.file_path is not None
        assert briefing.file_path.exists()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
