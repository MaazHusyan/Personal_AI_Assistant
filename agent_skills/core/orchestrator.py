"""
Orchestrator - Manages task state and coordinates watchers + skills.

Implements the 'Ralph Wiggum' persistence pattern:
- Creates task files for qwen to process
- Tracks iterations (max limit to prevent infinite loops)
- Re-injects prompt if task not complete
- Detects completion when file moves to /Done

Usage:
    orchestrator = Orchestrator(vault_path="/path/to/vault")
    
    # Create a new task
    task = orchestrator.create_task(
        task_id="process_inbox_001",
        prompt="Process all files in /Inbox, classify and move to appropriate folders",
        max_iterations=10
    )
    
    # Check if task is complete
    if orchestrator.is_task_complete("process_inbox_001"):
        orchestrator.complete_task("process_inbox_001")
    
    # Get pending tasks for re-injection
    pending = orchestrator.get_pending_tasks()
    for task in pending:
        if task.should_retry():
            # Re-inject prompt to qwen
            reinject_prompt(task.prompt)
"""

from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Any
from dataclasses import dataclass, field
import logging
import json


@dataclass
class Task:
    """Represents an orchestrated task."""
    id: str
    prompt: str
    status: str  # pending, running, completed, failed, max_iterations_exceeded
    created_at: datetime
    updated_at: datetime
    iterations: int = 0
    max_iterations: int = 10
    metadata: dict = field(default_factory=dict)
    last_error: Optional[str] = None
    completion_signal: Optional[str] = None
    file_path: Optional[Path] = None
    
    def should_retry(self) -> bool:
        """Check if task should be retried."""
        return (
            self.status in ["pending", "running"] and
            self.iterations < self.max_iterations
        )
    
    def can_continue(self) -> bool:
        """Check if task can continue (has iterations remaining)."""
        return self.iterations < self.max_iterations
    
    def increment_iteration(self) -> None:
        """Increment iteration counter."""
        self.iterations += 1
        self.updated_at = datetime.now()
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "id": self.id,
            "prompt": self.prompt,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "iterations": self.iterations,
            "max_iterations": self.max_iterations,
            "metadata": self.metadata,
            "last_error": self.last_error,
            "completion_signal": self.completion_signal,
        }
    
    @classmethod
    def from_dict(cls, data: dict, file_path: Path) -> "Task":
        """Create Task from dictionary."""
        return cls(
            id=data["id"],
            prompt=data["prompt"],
            status=data["status"],
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            iterations=data["iterations"],
            max_iterations=data["max_iterations"],
            metadata=data.get("metadata", {}),
            last_error=data.get("last_error"),
            completion_signal=data.get("completion_signal"),
            file_path=file_path,
        )


class Orchestrator:
    """
    Orchestrates AI Employee tasks with state management.
    
    Features:
    - Task lifecycle management (pending → running → completed/failed)
    - Iteration tracking with max limit
    - Ralph Wiggum loop (re-inject prompt until complete)
    - Completion detection (file-based or signal-based)
    - Persistent state (survives restarts)
    
    Task Lifecycle:
    1. create_task() → /Active_Tasks/{task_id}.md
    2. Task processed by qwen/skills
    3. If complete → move to /Done, status = completed
    4. If incomplete & iterations < max → re-inject prompt
    5. If iterations >= max → status = max_iterations_exceeded
    """
    
    def __init__(
        self,
        vault_path: Path | str,
        default_max_iterations: int = 10,
        state_ttl_hours: int = 24,
    ):
        """
        Initialize Orchestrator.
        
        Args:
            vault_path: Path to Obsidian vault root
            default_max_iterations: Default max iterations per task
            state_ttl_hours: Hours to keep completed task state
        """
        self.vault_path = Path(vault_path)
        self.default_max_iterations = default_max_iterations
        self.state_ttl_hours = state_ttl_hours
        
        # Folders
        self.active_tasks_folder = self.vault_path / "Active_Tasks"
        self.done_folder = self.vault_path / "Done" / "Tasks"
        self.failed_folder = self.vault_path / "Failed_Tasks"
        
        # State file
        self.state_file = self.vault_path / ".orchestrator_state.json"
        
        # Ensure folders exist
        self._ensure_folders()
        
        # Logging
        self.logger = logging.getLogger(self.__class__.__name__)
        self._setup_logging()
        
        # Task cache
        self._task_cache: dict[str, Task] = {}
        
        # Load existing state
        self._load_state()
    
    def _ensure_folders(self) -> None:
        """Ensure all required folders exist."""
        for folder in [
            self.active_tasks_folder,
            self.done_folder,
            self.failed_folder,
        ]:
            folder.mkdir(parents=True, exist_ok=True)
    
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
    
    def _load_state(self) -> None:
        """Load task state from file."""
        if not self.state_file.exists():
            return
        
        try:
            content = self.state_file.read_text(encoding="utf-8")
            state = json.loads(content)
            
            for task_id, task_data in state.get("tasks", {}).items():
                file_path = self.active_tasks_folder / f"{task_id}.md"
                task = Task.from_dict(task_data, file_path)
                self._task_cache[task_id] = task
            
            self.logger.info(f"Loaded {len(self._task_cache)} tasks from state")
        except Exception as e:
            self.logger.error(f"Failed to load state: {e}")
    
    def _save_state(self) -> None:
        """Save task state to file."""
        state = {
            "last_updated": datetime.now().isoformat(),
            "tasks": {
                task_id: task.to_dict()
                for task_id, task in self._task_cache.items()
            },
        }
        
        self.state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    
    def create_task(
        self,
        prompt: str,
        task_id: Optional[str] = None,
        max_iterations: Optional[int] = None,
        metadata: Optional[dict] = None,
        priority: str = "normal",
    ) -> Task:
        """
        Create a new task for qwen to process.
        
        Args:
            prompt: Task description/prompt for qwen
            task_id: Optional custom task ID (auto-generated if not provided)
            max_iterations: Override default max iterations
            metadata: Additional metadata
            priority: Task priority (low, normal, high, critical)
            
        Returns:
            Task object
            
        Example:
            task = orchestrator.create_task(
                prompt="Process all emails in /Inbox and classify them",
                task_id="email_triage_20260225",
                max_iterations=5,
                metadata={"source": "scheduled_job"}
            )
        """
        # Generate task ID if not provided
        if not task_id:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            task_id = f"task_{timestamp}"
        
        # Create task object
        now = datetime.now()
        task = Task(
            id=task_id,
            prompt=prompt,
            status="pending",
            created_at=now,
            updated_at=now,
            iterations=0,
            max_iterations=max_iterations or self.default_max_iterations,
            metadata={
                "priority": priority,
                **(metadata or {}),
            },
            file_path=self.active_tasks_folder / f"{task_id}.md",
        )
        
        # Write task file
        content = self._format_task_file(task)
        task.file_path.write_text(content, encoding="utf-8")
        
        # Cache and save state
        self._task_cache[task_id] = task
        self._save_state()
        
        self.logger.info(f"Created task: {task_id} (max_iterations: {task.max_iterations})")
        return task
    
    def _format_task_file(self, task: Task) -> str:
        """Format task as markdown file."""
        metadata_md = "\n".join(
            f"- **{key}**: {value}"
            for key, value in task.metadata.items()
        )
        
        return f"""---
task_id: {task.id}
status: {task.status}
created_at: {task.created_at.isoformat()}
updated_at: {task.updated_at.isoformat()}
iterations: {task.iterations}
max_iterations: {task.max_iterations}
priority: {task.metadata.get('priority', 'normal')}
---

# Task: {task.id}

## Status
**{task.status.upper()}**

## Priority
{task.metadata.get('priority', 'normal').upper()}

## Prompt
{task.prompt}

## Metadata
{metadata_md}

## Execution Log

| Iteration | Timestamp | Status | Notes |
|-----------|-----------|--------|-------|
| 0 | {task.created_at.strftime('%Y-%m-%d %H:%M')} | Created | - |

---

## Completion Criteria

*Task is complete when output files are moved to /Done folder.*

## Notes

*Add any additional notes or context below*

"""
    
    def get_task(self, task_id: str) -> Optional[Task]:
        """
        Get a task by ID.
        
        Args:
            task_id: Task ID
            
        Returns:
            Task object or None
        """
        # Check cache first
        if task_id in self._task_cache:
            return self._task_cache[task_id]
        
        # Scan active tasks folder
        task_file = self.active_tasks_folder / f"{task_id}.md"
        if task_file.exists():
            return self._parse_task_file(task_file, "pending")
        
        # Scan done folder
        done_file = self.done_folder / f"{task_id}.md"
        if done_file.exists():
            return self._parse_task_file(done_file, "completed")
        
        # Scan failed folder
        failed_file = self.failed_folder / f"{task_id}.md"
        if failed_file.exists():
            return self._parse_task_file(failed_file, "failed")
        
        return None
    
    def _parse_task_file(self, file_path: Path, default_status: str) -> Optional[Task]:
        """Parse a task file into a Task object."""
        content = file_path.read_text(encoding="utf-8")
        
        # Extract frontmatter
        metadata = self._parse_frontmatter(content)
        if not metadata:
            return None
        
        # Extract prompt from content
        prompt = self._extract_prompt(content)
        
        return Task(
            id=metadata.get("task_id", file_path.stem),
            prompt=prompt,
            status=metadata.get("status", default_status),
            created_at=datetime.fromisoformat(metadata["created_at"]),
            updated_at=datetime.fromisoformat(metadata["updated_at"]),
            iterations=int(metadata.get("iterations", 0)),
            max_iterations=int(metadata.get("max_iterations", self.default_max_iterations)),
            metadata={
                "priority": metadata.get("priority", "normal"),
            },
            file_path=file_path,
        )
    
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
        except Exception as e:
            self.logger.error(f"Failed to parse frontmatter: {e}")
            return None
    
    def _extract_prompt(self, content: str) -> str:
        """Extract prompt from task file content."""
        try:
            if "## Prompt" in content:
                prompt_section = content.split("## Prompt")[1]
                if "##" in prompt_section:
                    prompt_section = prompt_section.split("##")[0]
                return prompt_section.strip()
        except Exception:
            pass
        
        return ""
    
    def get_pending_tasks(self) -> list[Task]:
        """
        Get all pending/running tasks.
        
        Returns:
            List of Task objects
        """
        tasks = []
        
        if not self.active_tasks_folder.exists():
            return tasks
        
        for file_path in self.active_tasks_folder.glob("*.md"):
            try:
                task = self._parse_task_file(file_path, "pending")
                if task and task.status in ["pending", "running"]:
                    tasks.append(task)
                    self._task_cache[task.id] = task
            except Exception as e:
                self.logger.error(f"Failed to parse {file_path}: {e}")
        
        return tasks
    
    def is_task_complete(self, task_id: str) -> bool:
        """
        Check if a task is complete.
        
        Completion is detected when:
        1. Task file moved to /Done/Tasks
        2. Task status = "completed" in state
        
        Args:
            task_id: Task ID
            
        Returns:
            True if complete
        """
        # Check if file exists in done folder
        done_file = self.done_folder / f"{task_id}.md"
        if done_file.exists():
            return True
        
        # Check state
        task = self.get_task(task_id)
        if task and task.status == "completed":
            return True
        
        return False
    
    def complete_task(
        self,
        task_id: str,
        completion_signal: Optional[str] = None,
        result_metadata: Optional[dict] = None,
    ) -> bool:
        """
        Mark a task as complete and archive it.
        
        Args:
            task_id: Task ID
            completion_signal: Optional completion signal/message
            result_metadata: Optional result metadata
            
        Returns:
            True if successful
        """
        task = self.get_task(task_id)
        if not task:
            self.logger.error(f"Task not found: {task_id}")
            return False
        
        # Move to done folder
        done_path = self.done_folder / f"{task_id}.md"
        
        # Update content
        content = task.file_path.read_text(encoding="utf-8")
        content = content.replace(
            f"status: {task.status}",
            f"status: completed\ncompleted_at: {datetime.now().isoformat()}",
        )
        
        if completion_signal:
            content += f"\n\n## Completion Signal\n{completion_signal}\n"
        
        if result_metadata:
            content += "\n\n## Result\n"
            for key, value in result_metadata.items():
                content += f"- **{key}**: {value}\n"
        
        done_path.write_text(content, encoding="utf-8")
        
        # Remove from active
        if task.file_path != done_path:
            task.file_path.unlink(missing_ok=True)
        
        # Update task object
        task.file_path = done_path
        task.status = "completed"
        task.completion_signal = completion_signal
        task.metadata.update(result_metadata or {})
        
        # Update cache and state
        self._task_cache[task_id] = task
        self._save_state()
        
        self.logger.info(f"Completed task: {task_id}")
        return True
    
    def fail_task(
        self,
        task_id: str,
        error: str,
    ) -> bool:
        """
        Mark a task as failed.
        
        Args:
            task_id: Task ID
            error: Error message/reason
            
        Returns:
            True if successful
        """
        task = self.get_task(task_id)
        if not task:
            self.logger.error(f"Task not found: {task_id}")
            return False
        
        # Move to failed folder
        failed_path = self.failed_folder / f"{task_id}.md"
        
        # Update content
        content = task.file_path.read_text(encoding="utf-8")
        content = content.replace(
            f"status: {task.status}",
            f"status: failed\nfailed_at: {datetime.now().isoformat()}",
        )
        content += f"\n\n## Error\n{error}\n"
        
        failed_path.write_text(content, encoding="utf-8")
        
        # Remove from active
        if task.file_path != failed_path:
            task.file_path.unlink(missing_ok=True)
        
        # Update task object
        task.file_path = failed_path
        task.status = "failed"
        task.last_error = error
        
        # Update cache and state
        self._task_cache[task_id] = task
        self._save_state()
        
        self.logger.error(f"Failed task: {task_id} - {error}")
        return True
    
    def start_task(self, task_id: str) -> bool:
        """
        Mark a task as running.
        
        Args:
            task_id: Task ID
            
        Returns:
            True if successful
        """
        task = self.get_task(task_id)
        if not task:
            return False
        
        task.status = "running"
        task.increment_iteration()
        
        # Update file
        content = task.file_path.read_text(encoding="utf-8")
        content = content.replace("status: pending", "status: running")
        
        # Update iteration in table
        log_entry = f"| {task.iterations} | {datetime.now().strftime('%Y-%m-%d %H:%M')} | Running | - |\n"
        if "| 0 |" in content:
            content = content.replace("| 0 |", f"| 0 |\n{log_entry}")
        
        task.file_path.write_text(content, encoding="utf-8")
        
        # Update cache and state
        self._task_cache[task_id] = task
        self._save_state()
        
        return True
    
    def retry_task(self, task_id: str, reason: str = "") -> bool:
        """
        Retry a task (increment iteration, re-inject prompt).
        
        Args:
            task_id: Task ID
            reason: Reason for retry
            
        Returns:
            True if successful, False if max iterations exceeded
        """
        task = self.get_task(task_id)
        if not task:
            return False
        
        if not task.can_continue():
            task.status = "max_iterations_exceeded"
            self._task_cache[task_id] = task
            self._save_state()
            self.logger.warning(f"Task {task_id} exceeded max iterations")
            return False
        
        task.increment_iteration()
        task.status = "running"
        
        # Update file
        content = task.file_path.read_text(encoding="utf-8")
        
        # Add retry note to log
        log_entry = (
            f"| {task.iterations} | {datetime.now().strftime('%Y-%m-%d %H:%M')} | "
            f"Retry | {reason[:50]}... |\n"
        )
        if "| 0 |" in content:
            content = content.replace("| 0 |", f"| 0 |\n{log_entry}")
        
        task.file_path.write_text(content, encoding="utf-8")
        
        # Update cache and state
        self._task_cache[task_id] = task
        self._save_state()
        
        self.logger.info(f"Retrying task: {task_id} (iteration {task.iterations}/{task.max_iterations})")
        return True
    
    def get_statistics(self) -> dict:
        """
        Get orchestrator statistics.
        
        Returns:
            Dict with task counts by status
        """
        pending = len(self.get_pending_tasks())
        
        done_count = 0
        if self.done_folder.exists():
            done_count = len(list(self.done_folder.glob("*.md")))
        
        failed_count = 0
        if self.failed_folder.exists():
            failed_count = len(list(self.failed_folder.glob("*.md")))
        
        return {
            "pending": pending,
            "completed": done_count,
            "failed": failed_count,
            "total_active": pending,
            "total_processed": done_count + failed_count,
        }
    
    def cleanup_old_tasks(self, older_than_hours: int = 48) -> int:
        """
        Clean up old completed/failed tasks.
        
        Args:
            older_than_hours: Remove tasks older than this
            
        Returns:
            Number of tasks cleaned up
        """
        cutoff = datetime.now() - timedelta(hours=older_than_hours)
        cleaned = 0
        
        for folder in [self.done_folder, self.failed_folder]:
            if not folder.exists():
                continue
            
            for file_path in folder.glob("*.md"):
                try:
                    task = self._parse_task_file(file_path, "unknown")
                    if task and task.updated_at < cutoff:
                        file_path.unlink()
                        self._task_cache.pop(task.id, None)
                        cleaned += 1
                except Exception:
                    pass
        
        self._save_state()
        self.logger.info(f"Cleaned up {cleaned} old tasks")
        return cleaned
