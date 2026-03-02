"""
AI Employee - Main Runner

Orchestrates watchers and skills for autonomous operation.
"""

import argparse
import logging
import signal
import sys
import time
from pathlib import Path
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from agent_skills.core.config import Config
from agent_skills.core.vault_client import VaultClient
from agent_skills.core.qwen_client import QwenClient
from agent_skills.core.approval import ApprovalManager
from agent_skills.skills.email_triage import EmailTriageSkill
from agent_skills.skills.document_summarization import DocumentSummarizationSkill
from agent_skills.skills.task_classification import TaskClassificationSkill
from agent_skills.skills.email_send import EmailSendSkill
from agent_skills.watchers.gmail_watcher import GmailWatcher, EmailMessage
from agent_skills.watchers.file_watcher import FileWatcher, FileEvent

from typing import Optional


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("ai_employee")


class AIEmployee:
    """
    Main AI Employee orchestrator.
    
    Coordinates watchers and skills to process incoming information autonomously.
    """
    
    def __init__(self, config: Config):
        self.config = config
        self.vault_client = VaultClient(config)
        self.qwen_client = QwenClient(config)

        # Initialize skills
        self.email_triage = EmailTriageSkill(self.vault_client, self.qwen_client)
        self.doc_summary = DocumentSummarizationSkill(self.vault_client, self.qwen_client)
        self.task_classifier = TaskClassificationSkill(self.vault_client, self.qwen_client)
        self.email_sender = None  # Initialized after Gmail setup

        # Initialize watchers
        self.gmail_watcher: Optional[GmailWatcher] = None
        self.file_watcher: Optional[FileWatcher] = None

        self._running = False
    
    def setup_gmail(
        self,
        use_oauth: bool = True,
        credentials_path: str = "credentials.json",
        email_address: str = None,
        app_password: str = None,
    ) -> bool:
        """
        Set up Gmail watcher.
        
        Args:
            use_oauth: Use OAuth2 (True) or IMAP (False)
            credentials_path: Path to Gmail credentials
            email_address: Gmail address (for IMAP)
            app_password: Gmail app password (for IMAP)
            
        Returns:
            True if setup successful
        """
        self.gmail_watcher = GmailWatcher(
            vault_path=self.config.vault_root,
            credentials_path=credentials_path if use_oauth else None,
            email_address=email_address if not use_oauth else None,
            app_password=app_password if not use_oauth else None,
        )

        if use_oauth:
            success = self.gmail_watcher.setup_oauth()
        else:
            success = self.gmail_watcher.setup_imap()

        if success:
            logger.info("Gmail watcher configured successfully")
            # Initialize email sender with Gmail watcher
            self.email_sender = EmailSendSkill(self.vault_client, self.gmail_watcher)
        else:
            logger.warning("Gmail watcher setup failed - will run in file-only mode")

        return success
    
    def setup_file_watcher(self, watch_dir: Path) -> None:
        """
        Set up file system watcher.
        
        Args:
            watch_dir: Directory to watch for new files
        """
        self.file_watcher = FileWatcher(
            vault_path=self.config.vault_root,
            watch_dir=watch_dir,
        )
        logger.info(f"File watcher configured for: {watch_dir}")

    def _run_gmail_watcher(self, poll_interval: int) -> None:
        """Run Gmail watcher in a thread."""
        if self.gmail_watcher:
            self.gmail_watcher.check_interval = poll_interval
            self.gmail_watcher.run()

    def start(self, gmail_poll_interval: int = 60) -> None:
        """
        Start the AI Employee.
        
        Args:
            gmail_poll_interval: Seconds between Gmail checks
        """
        self._running = True
        
        # Set up signal handlers
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)
        
        logger.info("AI Employee starting...")
        
        # Start watchers in separate threads
        if self.gmail_watcher:
            import threading
            gmail_thread = threading.Thread(
                target=self._run_gmail_watcher,
                args=(gmail_poll_interval,),
                daemon=True,
            )
            gmail_thread.start()
            logger.info("Gmail watcher started")
        
        if self.file_watcher:
            self.file_watcher.start()
            logger.info("File watcher started")
        
        # Main loop - process inbox items
        logger.info("Starting main processing loop...")
        last_email_check = time.time()
        
        while self._running:
            try:
                self._process_inbox()
                
                # Check for approved emails to send (every 60 seconds)
                current_time = time.time()
                if current_time - last_email_check > 60 and self.email_sender:
                    sent = self.email_sender.send_approved_emails()
                    if sent:
                        logger.info(f"Sent {len(sent)} approved email(s)")
                    last_email_check = current_time
                    
            except Exception as e:
                logger.error(f"Error in processing loop: {e}")

            time.sleep(10)  # Check inbox every 10 seconds
    
    def stop(self) -> None:
        """Stop the AI Employee."""
        logger.info("AI Employee shutting down...")
        self._running = False
        
        if self.file_watcher:
            self.file_watcher.stop()
        if self.gmail_watcher:
            self.gmail_watcher.stop()
        
        logger.info("AI Employee stopped")
    
    def _handle_shutdown(self, signum, frame):
        """Handle shutdown signals."""
        logger.info(f"Received signal {signum}, shutting down...")
        self.stop()
        sys.exit(0)
    
    def _process_inbox(self) -> None:
        """Process items in the inbox."""
        inbox_files = self.vault_client.list_files("inbox")
        
        for file_path in inbox_files:
            try:
                self._process_inbox_file(file_path)
            except Exception as e:
                logger.error(f"Error processing {file_path}: {e}")
    
    def _process_inbox_file(self, file_path: Path) -> None:
        """Process a single inbox file."""
        content = self.vault_client.read(file_path)
        if not content:
            return
        
        # Check if already processed
        if "processed: true" in content:
            return
        
        # Detect file type and process accordingly
        if "email_id:" in content:
            self._process_email_file(file_path, content)
        elif "source_file:" in content:
            self._process_imported_file(file_path, content)
        else:
            self._process_generic_file(file_path, content)
    
    def _process_email_file(self, file_path: Path, content: str) -> None:
        """Process an email file with triage skill."""
        # Extract email metadata (simplified parsing)
        subject = self._extract_metadata_field(content, "subject:")
        sender = self._extract_metadata_field(content, "sender:")
        body = content.split("## Content")[1].split("---")[0].strip() if "## Content" in content else content
        
        # Run email triage
        result = self.email_triage.execute(
            subject=subject,
            body=body,
            sender=sender,
        )
        
        if result.success:
            # Update file with processing result
            updated_content = content.replace(
                "*Pending classification by Email_Triage_Skill*",
                f"""**Classification Complete**

- **Priority**: {result.output.get('priority', 'unknown')}
- **Category**: {result.output.get('category', 'unknown')}
- **Action**: {result.output.get('suggested_action', 'none')}
- **Confidence**: {result.confidence:.0%}
- **Reasoning**: {result.output.get('reasoning', '')}
"""
            )
            updated_content = updated_content.replace("processed: false", "processed: true")
            
            # Move to appropriate folder based on priority
            if result.output.get("priority") in ["urgent", "high"]:
                self.vault_client.move_to_needs_action(file_path.name, updated_content)
                logger.info(f"High priority email moved to Needs_Action: {file_path.name}")
            else:
                self.vault_client.write(file_path, updated_content)
            
            self.vault_client.log_execution(
                {"subject": subject, "sender": sender},
                result,
            )
    
    def _process_imported_file(self, file_path: Path, content: str) -> None:
        """Process an imported file with summarization skill."""
        # Extract content from markdown wrapper
        if "## Content" in content:
            body = content.split("## Content")[1].split("---")[0].strip()
        else:
            body = content
        
        source_file = self._extract_metadata_field(content, "source_file:")
        
        # Run document summarization
        result = self.doc_summary.execute(
            document_text=body,
            document_title=source_file,
        )
        
        if result.success:
            # Add summary to content
            summary_section = "\n\n## AI Summary\n\n"
            for bullet in result.output.get("summary", []):
                summary_section += f"- {bullet}\n"
            
            if result.output.get("key_decisions_required"):
                summary_section += "\n### Decisions Required\n\n"
                for decision in result.output["key_decisions_required"]:
                    summary_section += f"- {decision}\n"
            
            updated_content = content + summary_section
            updated_content = updated_content.replace("processed: false", "processed: true")
            
            self.vault_client.write(file_path, updated_content)
            logger.info(f"File summarized: {file_path.name}")
    
    def _process_generic_file(self, file_path: Path, content: str) -> None:
        """Process a generic markdown file."""
        # Try to detect if it's a task
        if any(kw in content.lower() for kw in ["todo", "task", "action"]):
            result = self.task_classifier.execute(
                task_description=content[:500],
                context=str(file_path),
            )
            
            if result.success:
                # Add classification metadata
                prefix = f"""---
task_category: {result.output.get('category', 'unknown')}
task_priority: {result.output.get('priority', 'medium')}
estimated_effort: {result.output.get('estimated_effort', 'unknown')}
processed: true
---

"""
                updated_content = prefix + content
                self.vault_client.move_to_needs_action(file_path.name, updated_content)
                logger.info(f"Task classified and moved to Needs_Action: {file_path.name}")
        else:
            # Just mark as processed
            updated_content = content.replace("processed: false", "processed: true")
            self.vault_client.write(file_path, updated_content)
    
    def _extract_metadata_field(self, content: str, field: str) -> str:
        """Extract a field from YAML frontmatter."""
        for line in content.split("\n"):
            if line.startswith(field):
                return line.split(":", 1)[1].strip()
        return ""
    
    def _process_new_email(self, email_msg: EmailMessage) -> None:
        """Callback for new email detected."""
        logger.info(f"New email detected: {email_msg.subject}")
    
    def _process_new_file(self, file_event: FileEvent) -> None:
        """Callback for new file detected."""
        logger.info(f"New file detected: {file_event.path.name}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="AI Employee - Autonomous AI Worker")
    parser.add_argument(
        "--gmail",
        action="store_true",
        help="Enable Gmail watcher",
    )
    parser.add_argument(
        "--gmail-oauth",
        action="store_true",
        help="Use OAuth2 for Gmail (default: IMAP)",
    )
    parser.add_argument(
        "--credentials",
        type=str,
        default="credentials.json",
        help="Path to Gmail credentials.json",
    )
    parser.add_argument(
        "--email",
        type=str,
        help="Gmail email address (for IMAP)",
    )
    parser.add_argument(
        "--app-password",
        type=str,
        help="Gmail app password (for IMAP)",
    )
    parser.add_argument(
        "--watch-dir",
        type=Path,
        default=Path.home() / "Downloads",
        help="Directory to watch for files",
    )
    parser.add_argument(
        "--poll-interval",
        type=int,
        default=60,
        help="Gmail poll interval in seconds",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose logging",
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Load configuration
    config = Config()
    
    # Create AI Employee
    employee = AIEmployee(config)
    
    # Set up Gmail if requested
    if args.gmail:
        if args.gmail_oauth:
            employee.setup_gmail(
                use_oauth=True,
                credentials_path=args.credentials,
            )
        else:
            if not args.email or not args.app_password:
                logger.error("Email and app-password required for IMAP mode")
                sys.exit(1)
            employee.setup_gmail(
                use_oauth=False,
                email_address=args.email,
                app_password=args.app_password,
            )
    
    # Set up file watcher (always enabled)
    employee.setup_file_watcher(args.watch_dir)
    
    # Start
    try:
        employee.start(gmail_poll_interval=args.poll_interval)
    except KeyboardInterrupt:
        employee.stop()


if __name__ == "__main__":
    main()
