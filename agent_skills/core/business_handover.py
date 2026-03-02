"""
Business Handover - Autonomous Business Audit & CEO Briefing Generator.

Generates periodic business summaries by analyzing:
- Completed tasks from the week
- Bank transactions / revenue
- Bottlenecks and inefficiencies
- Proactive suggestions for improvement

Usage:
    handover = BusinessHandover(vault_path="/path/to/vault")
    
    # Generate weekly briefing
    briefing = handover.generate_weekly_briefing(
        week_start=datetime(2026, 2, 17),
        week_end=datetime(2026, 2, 24)
    )
    
    # briefing contains:
    # - Revenue summary
    # - Tasks completed
    # - Bottlenecks identified
    # - Proactive suggestions
"""

from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Any
from dataclasses import dataclass, field
import logging
import json
import re


@dataclass
class WeeklyBriefing:
    """Represents a weekly CEO briefing."""
    week_start: datetime
    week_end: datetime
    generated_at: datetime
    revenue: dict = field(default_factory=dict)
    tasks_completed: list[dict] = field(default_factory=list)
    bottlenecks: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    file_path: Optional[Path] = None
    
    def to_markdown(self) -> str:
        """Convert briefing to markdown format."""
        date_range = (
            f"{self.week_start.strftime('%Y-%m-%d')} to "
            f"{self.week_end.strftime('%Y-%m-%d')}"
        )
        
        content = f"""---
type: weekly_briefing
week_start: {self.week_start.isoformat()}
week_end: {self.week_end.isoformat()}
generated_at: {self.generated_at.isoformat()}
---

# 📊 Weekly CEO Briefing

**Period**: {date_range}  
**Generated**: {self.generated_at.strftime('%Y-%m-%d %H:%M')}

---

## 💰 Revenue Summary

"""
        
        if self.revenue:
            for key, value in self.revenue.items():
                content += f"- **{key.replace('_', ' ').title()}**: ${value:,.2f}\n"
        else:
            content += "*No revenue data available*\n"
        
        content += f"""
---

## ✅ Tasks Completed

**Total**: {len(self.tasks_completed)}

"""
        
        if self.tasks_completed:
            # Group by category
            by_category = {}
            for task in self.tasks_completed:
                category = task.get("category", "Other")
                if category not in by_category:
                    by_category[category] = []
                by_category[category].append(task)
            
            for category, tasks in sorted(by_category.items()):
                content += f"### {category}\n\n"
                for task in tasks:
                    content += f"- [x] {task.get('title', 'Unknown task')}\n"
                    if task.get("effort"):
                        content += f"  - Effort: {task['effort']}\n"
                content += "\n"
        else:
            content += "*No tasks completed this week*\n"
        
        content += """---

## 🚧 Bottlenecks Identified

"""
        
        if self.bottlenecks:
            for i, bottleneck in enumerate(self.bottlenecks, 1):
                content += f"{i}. {bottleneck}\n"
        else:
            content += "*No bottlenecks identified*\n"
        
        content += """
---

## 💡 Proactive Suggestions

"""
        
        if self.suggestions:
            for i, suggestion in enumerate(self.suggestions, 1):
                content += f"{i}. {suggestion}\n"
        else:
            content += "*No suggestions at this time*\n"
        
        content += """
---

## 📈 Key Metrics

"""
        
        if self.metrics:
            for key, value in self.metrics.items():
                content += f"- **{key.replace('_', ' ').title()}**: {value}\n"
        else:
            content += "*No metrics tracked*\n"
        
        content += """
---

## 📝 Notes

*This briefing was generated automatically by your AI Employee.*

*Review suggestions and move this file to /Approved for action items.*
"""
        
        return content


class BusinessHandover:
    """
    Generates autonomous business audits and CEO briefings.
    
    Features:
    - Weekly briefing generation
    - Revenue analysis from transaction logs
    - Task completion analysis
    - Bottleneck detection
    - Proactive suggestions based on patterns
    
    Usage:
        handover = BusinessHandover(vault_path="/path/to/vault")
        briefing = handover.generate_weekly_briefing()
        handover.save_briefing(briefing)
    """
    
    def __init__(
        self,
        vault_path: Path | str,
        briefing_folder: Optional[Path | str] = None,
    ):
        """
        Initialize Business Handover.
        
        Args:
            vault_path: Path to Obsidian vault root
            briefing_folder: Optional custom folder for briefings
        """
        self.vault_path = Path(vault_path)
        self.briefing_folder = (
            Path(briefing_folder) if briefing_folder
            else self.vault_path / "Business_Handovers"
        )
        
        # Ensure briefing folder exists
        self.briefing_folder.mkdir(parents=True, exist_ok=True)
        
        # Logging
        self.logger = logging.getLogger(self.__class__.__name__)
        self._setup_logging()
    
    def _setup_logging(self) -> None:
        """Set up logging."""
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
                )
            )
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)
    
    def generate_weekly_briefing(
        self,
        week_start: Optional[datetime] = None,
        week_end: Optional[datetime] = None,
    ) -> WeeklyBriefing:
        """
        Generate a weekly CEO briefing.
        
        Args:
            week_start: Start of week (defaults to 7 days ago)
            week_end: End of week (defaults to now)
            
        Returns:
            WeeklyBriefing object
        """
        # Default to last 7 days
        if not week_end:
            week_end = datetime.now()
        if not week_start:
            week_start = week_end - timedelta(days=7)
        
        self.logger.info(
            f"Generating weekly briefing: "
            f"{week_start.strftime('%Y-%m-%d')} to {week_end.strftime('%Y-%m-%d')}"
        )
        
        # Gather data
        revenue = self._analyze_revenue(week_start, week_end)
        tasks = self._analyze_completed_tasks(week_start, week_end)
        bottlenecks = self._detect_bottlenecks(tasks)
        suggestions = self._generate_suggestions(revenue, tasks, bottlenecks)
        metrics = self._calculate_metrics(tasks, revenue)
        
        # Create briefing
        briefing = WeeklyBriefing(
            week_start=week_start,
            week_end=week_end,
            generated_at=datetime.now(),
            revenue=revenue,
            tasks_completed=tasks,
            bottlenecks=bottlenecks,
            suggestions=suggestions,
            metrics=metrics,
        )
        
        self.logger.info(
            f"Briefing generated: {len(tasks)} tasks, "
            f"${revenue.get('total', 0):,.2f} revenue"
        )
        
        return briefing
    
    def _analyze_revenue(
        self,
        week_start: datetime,
        week_end: datetime,
    ) -> dict:
        """
        Analyze revenue from transaction logs.
        
        Looks for:
        - Bank_Transactions.md
        - Payment records in Done folder
        - Invoice files
        """
        revenue = {"total": 0.0, "transactions": 0}
        
        # Look for transaction files
        transaction_files = [
            self.vault_path / "Bank_Transactions.md",
            self.vault_path / "Transactions.md",
            self.vault_path / "Accounting" / "Transactions.md",
        ]
        
        for file_path in transaction_files:
            if file_path.exists():
                try:
                    content = file_path.read_text(encoding="utf-8")
                    amounts = self._extract_amounts(content, week_start, week_end)
                    revenue["total"] += amounts["total"]
                    revenue["transactions"] += amounts["count"]
                except Exception as e:
                    self.logger.debug(f"Failed to parse {file_path}: {e}")
        
        # Look for completed payment records
        done_folder = self.vault_path / "Done"
        if done_folder.exists():
            for file_path in done_folder.glob("**/*.md"):
                try:
                    content = file_path.read_text(encoding="utf-8")
                    if "payment" in content.lower() or "invoice" in content.lower():
                        amounts = self._extract_amounts(content, week_start, week_end)
                        revenue["total"] += amounts["total"]
                except Exception:
                    pass
        
        return revenue
    
    def _extract_amounts(
        self,
        content: str,
        week_start: datetime,
        week_end: datetime,
    ) -> dict:
        """Extract monetary amounts from content."""
        total = 0.0
        count = 0
        
        # Look for currency patterns: $100, $1,000.00, etc.
        currency_pattern = r'\$?([\d,]+\.?\d*)'
        
        # Look for positive amounts (revenue)
        for match in re.finditer(currency_pattern, content):
            try:
                amount = float(match.group(1).replace(",", ""))
                if amount > 0:
                    total += amount
                    count += 1
            except ValueError:
                pass
        
        return {"total": total, "count": count}
    
    def _analyze_completed_tasks(
        self,
        week_start: datetime,
        week_end: datetime,
    ) -> list[dict]:
        """
        Analyze completed tasks from the week.
        
        Looks in:
        - /Done folder
        - Task completion logs
        """
        tasks = []
        done_folder = self.vault_path / "Done"
        
        if not done_folder.exists():
            return tasks
        
        # Scan Done folder for task files
        for file_path in done_folder.glob("**/*.md"):
            try:
                content = file_path.read_text(encoding="utf-8")
                metadata = self._parse_frontmatter(content)
                
                if not metadata:
                    continue
                
                # Check if completed within date range
                completed_at = metadata.get("completed_at")
                if completed_at:
                    try:
                        completed_date = datetime.fromisoformat(completed_at)
                        if not (week_start <= completed_date <= week_end):
                            continue
                    except ValueError:
                        pass
                
                # Extract task info
                task_info = {
                    "title": metadata.get("subject", metadata.get("task_id", file_path.stem)),
                    "category": metadata.get("task_category", metadata.get("category", "General")),
                    "effort": metadata.get("estimated_effort", "Unknown"),
                    "priority": metadata.get("task_priority", metadata.get("priority", "normal")),
                    "file": str(file_path),
                }
                
                tasks.append(task_info)
                
            except Exception as e:
                self.logger.debug(f"Failed to parse {file_path}: {e}")
        
        # Also check Active_Tasks for recently completed
        active_folder = self.vault_path / "Active_Tasks"
        if active_folder.exists():
            for file_path in active_folder.glob("*.md"):
                try:
                    content = file_path.read_text(encoding="utf-8")
                    if "status: completed" in content:
                        metadata = self._parse_frontmatter(content)
                        if metadata:
                            tasks.append({
                                "title": metadata.get("task_id", file_path.stem),
                                "category": "Project",
                                "effort": "Unknown",
                                "priority": metadata.get("priority", "normal"),
                                "file": str(file_path),
                            })
                except Exception:
                    pass
        
        return tasks
    
    def _detect_bottlenecks(self, tasks: list[dict]) -> list[str]:
        """
        Detect bottlenecks from task patterns.
        
        Looks for:
        - High number of pending items
        - Tasks taking too long
        - Repeated retries
        """
        bottlenecks = []
        
        # Check for pending approvals
        pending_approval = self.vault_path / "Pending_Approval"
        if pending_approval.exists():
            pending_count = len(list(pending_approval.glob("*.md")))
            if pending_count > 5:
                bottlenecks.append(
                    f"{pending_count} items awaiting approval - consider batch review"
                )
        
        # Check for items in Needs_Action
        needs_action = self.vault_path / "Needs_Action"
        if needs_action.exists():
            pending_count = len(list(needs_action.glob("*.md")))
            if pending_count > 10:
                bottlenecks.append(
                    f"{pending_count} items in Needs_Action - backlog building up"
                )
        
        # Check for tasks with many iterations
        for task in tasks:
            if task.get("effort") == "Unknown":
                bottlenecks.append(
                    "Tasks without effort estimation - hard to prioritize"
                )
                break
        
        # Check inbox backlog
        inbox = self.vault_path / "Inbox"
        if inbox.exists():
            inbox_count = len(list(inbox.glob("*.md")))
            if inbox_count > 20:
                bottlenecks.append(
                    f"{inbox_count} unprocessed items in Inbox - processing lag"
                )
        
        return bottlenecks
    
    def _generate_suggestions(
        self,
        revenue: dict,
        tasks: list[dict],
        bottlenecks: list[str],
    ) -> list[str]:
        """
        Generate proactive suggestions based on analysis.
        
        Patterns:
        - Low revenue → Suggest outreach
        - Many bottlenecks → Suggest automation
        - Task patterns → Suggest optimizations
        """
        suggestions = []
        
        # Revenue-based suggestions
        if revenue.get("total", 0) == 0:
            suggestions.append(
                "No revenue recorded this week - review outstanding invoices"
            )
        elif revenue.get("total", 0) < 100:
            suggestions.append(
                "Low revenue this week - consider following up on leads"
            )
        
        # Task-based suggestions
        if len(tasks) == 0:
            suggestions.append(
                "No tasks completed this week - review priorities and blockers"
            )
        elif len(tasks) > 20:
            suggestions.append(
                f"High task completion ({len(tasks)} tasks) - ensure quality isn't suffering"
            )
        
        # Bottleneck-based suggestions
        if len(bottlenecks) > 3:
            suggestions.append(
                "Multiple bottlenecks detected - consider a process review session"
            )
        
        # Approval suggestions
        pending_approval = self.vault_path / "Pending_Approval"
        if pending_approval.exists():
            pending_count = len(list(pending_approval.glob("*.md")))
            if pending_count > 0:
                suggestions.append(
                    f"{pending_count} pending approvals - review in /Pending_Approval"
                )
        
        # Automation suggestions
        inbox = self.vault_path / "Inbox"
        if inbox.exists():
            inbox_count = len(list(inbox.glob("*.md")))
            if inbox_count > 10:
                suggestions.append(
                    "Consider adding more automated classification rules for Inbox"
                )
        
        return suggestions
    
    def _calculate_metrics(
        self,
        tasks: list[dict],
        revenue: dict,
    ) -> dict:
        """Calculate key metrics for the briefing."""
        metrics = {}
        
        # Task metrics
        metrics["tasks_completed"] = len(tasks)
        metrics["avg_tasks_per_day"] = round(len(tasks) / 7, 1)
        
        # Category breakdown
        categories = {}
        for task in tasks:
            cat = task.get("category", "Other")
            categories[cat] = categories.get(cat, 0) + 1
        
        if categories:
            top_category = max(categories, key=categories.get)
            metrics["top_category"] = f"{top_category} ({categories[top_category]} tasks)"
        
        # Revenue metrics
        if revenue.get("total", 0) > 0:
            metrics["revenue_total"] = f"${revenue['total']:,.2f}"
            metrics["revenue_transactions"] = revenue.get("transactions", 0)
        
        # Efficiency metric (tasks / bottlenecks ratio)
        bottlenecks = self._detect_bottlenecks(tasks)
        if bottlenecks:
            metrics["bottleneck_count"] = len(bottlenecks)
        
        return metrics
    
    def _parse_frontmatter(self, content: str) -> Optional[dict]:
        """Parse YAML frontmatter from content."""
        if not content.startswith("---"):
            return None
        
        try:
            end = content.index("---", 3)
            frontmatter = content[4:end].strip()
            
            metadata = {}
            for line in frontmatter.split("\n"):
                if ":" in line:
                    key, value = line.split(":", 1)
                    metadata[key.strip()] = value.strip()
            
            return metadata
        except Exception:
            return None
    
    def save_briefing(
        self,
        briefing: WeeklyBriefing,
        filename: Optional[str] = None,
    ) -> Path:
        """
        Save briefing to file.
        
        Args:
            briefing: WeeklyBriefing object
            filename: Optional custom filename
            
        Returns:
            Path to saved file
        """
        if not filename:
            filename = (
                f"Weekly_Briefing_{briefing.week_start.strftime('%Y%m%d')}.md"
            )
        
        file_path = self.briefing_folder / filename
        content = briefing.to_markdown()
        
        file_path.write_text(content, encoding="utf-8")
        briefing.file_path = file_path
        
        self.logger.info(f"Briefing saved to: {file_path}")
        return file_path
    
    def generate_and_save(
        self,
        week_start: Optional[datetime] = None,
        week_end: Optional[datetime] = None,
    ) -> WeeklyBriefing:
        """
        Generate and save a weekly briefing in one call.
        
        Args:
            week_start: Start of week
            week_end: End of week
            
        Returns:
            WeeklyBriefing object
        """
        briefing = self.generate_weekly_briefing(week_start, week_end)
        self.save_briefing(briefing)
        return briefing
    
    def get_briefing_history(self) -> list[Path]:
        """
        Get list of all saved briefings.
        
        Returns:
            List of briefing file paths
        """
        if not self.briefing_folder.exists():
            return []
        
        return sorted(
            self.briefing_folder.glob("Weekly_Briefing_*.md"),
            reverse=True,
        )
