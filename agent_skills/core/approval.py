"""
Approval Manager - Human-in-the-Loop (HITL) for sensitive actions.

Provides a file-based approval workflow:
1. AI creates approval request in /Pending_Approval
2. Human reviews and moves to /Approved or /Rejected
3. System executes approved actions automatically

Usage:
    approval_mgr = ApprovalManager(vault_path="/path/to/vault")
    
    # Create approval request for sensitive action
    approval_mgr.create_approval_request(
        action_type="payment",
        details={
            "amount": 500.00,
            "recipient": "Client A",
            "reason": "Invoice #1234"
        }
    )
    
    # Check for approved actions
    approved = approval_mgr.get_approved()
    for request in approved:
        execute_action(request)
        approval_mgr.archive_request(request)
"""

from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Any
from dataclasses import dataclass, field
import logging
import json


@dataclass
class ApprovalRequest:
    """Represents an approval request."""
    id: str
    action_type: str
    details: dict
    created_at: datetime
    expires_at: datetime
    status: str  # pending, approved, rejected, expired
    file_path: Path
    metadata: dict = field(default_factory=dict)
    
    def is_expired(self) -> bool:
        """Check if request has expired."""
        return datetime.now() > self.expires_at
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "action_type": self.action_type,
            "details": self.details,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "status": self.status,
            "metadata": self.metadata,
        }


class ApprovalManager:
    """
    Manages Human-in-the-Loop approval requests.
    
    Workflow:
    1. Create approval request → /Pending_Approval/{ACTION_TYPE}_{id}.md
    2. Human moves file to /Approved or /Rejected
    3. System polls /Approved for actions to execute
    4. Executed requests archived to /Done/Approvals/
    
    File Movement Rules:
    - Pending → Approved: User approves action
    - Pending → Rejected: User denies action
    - Approved → Done/Approvals: After execution
    - Rejected → Done/Approvals: For record keeping
    """
    
    def __init__(
        self,
        vault_path: Path | str,
        auto_expire_hours: int = 24,
    ):
        """
        Initialize Approval Manager.
        
        Args:
            vault_path: Path to Obsidian vault root
            auto_expire_hours: Hours after which pending requests expire
        """
        self.vault_path = Path(vault_path)
        self.auto_expire_hours = auto_expire_hours
        
        # Approval folders
        self.pending_folder = self.vault_path / "Pending_Approval"
        self.approved_folder = self.vault_path / "Approved"
        self.rejected_folder = self.vault_path / "Rejected"
        self.archive_folder = self.vault_path / "Done" / "Approvals"
        
        # Ensure all folders exist
        self._ensure_folders()
        
        # Logging
        self.logger = logging.getLogger(self.__class__.__name__)
        self._setup_logging()
        
        # Request cache
        self._request_cache: dict[str, ApprovalRequest] = {}
    
    def _ensure_folders(self) -> None:
        """Ensure all required folders exist."""
        for folder in [
            self.pending_folder,
            self.approved_folder,
            self.rejected_folder,
            self.archive_folder,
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
    
    def create_approval_request(
        self,
        action_type: str,
        details: dict,
        expires_hours: Optional[int] = None,
        metadata: Optional[dict] = None,
        priority: str = "normal",  # low, normal, high, critical
    ) -> ApprovalRequest:
        """
        Create a new approval request.
        
        Args:
            action_type: Type of action (payment, delete, send_email, etc.)
            details: Action-specific details
            expires_hours: Override default expiration time
            metadata: Additional metadata to store
            priority: Request priority level
            
        Returns:
            ApprovalRequest object
            
        Example:
            request = approval_mgr.create_approval_request(
                action_type="payment",
                details={
                    "amount": 500.00,
                    "recipient": "Client A",
                    "bank_account": "XXXX1234",
                    "reference": "Invoice #1234"
                },
                priority="high"
            )
        """
        # Generate unique ID
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        request_id = f"{action_type.upper()}_{timestamp}"
        
        # Calculate expiration
        expires_at = datetime.now() + timedelta(
            hours=expires_hours or self.auto_expire_hours
        )
        
        # Create request object
        request = ApprovalRequest(
            id=request_id,
            action_type=action_type,
            details=details,
            created_at=datetime.now(),
            expires_at=expires_at,
            status="pending",
            file_path=self.pending_folder / f"{request_id}.md",
            metadata={
                "priority": priority,
                **(metadata or {}),
            },
        )
        
        # Write approval request file
        content = self._format_approval_file(request)
        request.file_path.write_text(content, encoding="utf-8")
        
        # Cache request
        self._request_cache[request_id] = request
        
        self.logger.info(
            f"Created approval request: {request_id} "
            f"(expires: {expires_at.strftime('%Y-%m-%d %H:%M')})"
        )
        
        return request
    
    def _format_approval_file(self, request: ApprovalRequest) -> str:
        """Format approval request as markdown file."""
        details_md = "\n".join(
            f"- **{key}**: {value}"
            for key, value in request.details.items()
        )
        
        return f"""---
type: approval_request
request_id: {request.id}
action_type: {request.action_type}
created_at: {request.created_at.isoformat()}
expires_at: {request.expires_at.isoformat()}
status: {request.status}
priority: {request.metadata.get('priority', 'normal')}
---

# Approval Request: {request.id}

## Action Type
**{request.action_type.replace('_', ' ').title()}**

## Priority
{request.metadata.get('priority', 'normal').upper()}

## Details
{details_md}

## Instructions

### To Approve
Move this file to the `/Approved` folder.

### To Reject
Move this file to the `/Rejected` folder with a reason added below.

### Auto-Expire
This request will expire at: **{request.expires_at.strftime("%Y-%m-%d %H:%M")}**

---

## Execution Log

*This section will be populated after approval/rejection*
"""
    
    def get_pending(self) -> list[ApprovalRequest]:
        """
        Get all pending approval requests.
        
        Returns:
            List of pending ApprovalRequest objects
        """
        return self._scan_folder(self.pending_folder, "pending")
    
    def get_approved(self) -> list[ApprovalRequest]:
        """
        Get all approved approval requests ready for execution.
        
        Returns:
            List of approved ApprovalRequest objects
        """
        return self._scan_folder(self.approved_folder, "approved")
    
    def get_rejected(self) -> list[ApprovalRequest]:
        """
        Get all rejected approval requests.
        
        Returns:
            List of rejected ApprovalRequest objects
        """
        return self._scan_folder(self.rejected_folder, "rejected")
    
    def _scan_folder(
        self,
        folder: Path,
        status: str,
    ) -> list[ApprovalRequest]:
        """
        Scan a folder for approval request files.
        
        Args:
            folder: Folder to scan
            status: Expected status of requests
            
        Returns:
            List of ApprovalRequest objects
        """
        requests = []
        
        if not folder.exists():
            return requests
        
        for file_path in folder.glob("*.md"):
            try:
                request = self._parse_approval_file(file_path, status)
                if request:
                    requests.append(request)
                    self._request_cache[request.id] = request
            except Exception as e:
                self.logger.error(f"Failed to parse {file_path}: {e}")
        
        return requests
    
    def _parse_approval_file(
        self,
        file_path: Path,
        status: str,
    ) -> Optional[ApprovalRequest]:
        """
        Parse an approval request file.
        
        Args:
            file_path: Path to the file
            status: Current status based on folder location
            
        Returns:
            ApprovalRequest object or None
        """
        content = file_path.read_text(encoding="utf-8")
        
        # Extract frontmatter
        metadata = self._parse_frontmatter(content)
        if not metadata:
            return None
        
        # Extract details from content
        details = self._extract_details(content)
        
        return ApprovalRequest(
            id=metadata.get("request_id", file_path.stem),
            action_type=metadata.get("action_type", "unknown"),
            details=details,
            created_at=datetime.fromisoformat(metadata["created_at"]),
            expires_at=datetime.fromisoformat(metadata["expires_at"]),
            status=status,
            file_path=file_path,
            metadata={
                "priority": metadata.get("priority", "normal"),
            },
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
                    key = key.strip()
                    value = value.strip()
                    
                    # Parse ISO dates
                    if key.endswith("_at") and "T" in value:
                        value = value
                    # Parse booleans
                    elif value.lower() == "true":
                        value = True
                    elif value.lower() == "false":
                        value = False
                    
                    metadata[key] = value
            
            return metadata
        except Exception as e:
            self.logger.error(f"Failed to parse frontmatter: {e}")
            return None
    
    def _extract_details(self, content: str) -> dict:
        """Extract details section from content."""
        details = {}
        
        try:
            # Find Details section
            if "## Details" in content:
                details_section = content.split("## Details")[1]
                if "##" in details_section:
                    details_section = details_section.split("##")[0]
                
                for line in details_section.split("\n"):
                    if line.startswith("- **") and "**:" in line:
                        key = line.split("**")[1]
                        value = line.split("**:")[-1].strip()
                        details[key] = value
        except Exception:
            pass
        
        return details
    
    def approve_request(
        self,
        request_id: str,
        notes: Optional[str] = None,
    ) -> bool:
        """
        Approve a request (move to Approved folder).
        
        Args:
            request_id: ID of the request to approve
            notes: Optional approval notes
            
        Returns:
            True if successful
        """
        request = self._find_request(request_id)
        if not request:
            self.logger.error(f"Request not found: {request_id}")
            return False
        
        # Move file to approved folder
        new_path = self.approved_folder / f"{request_id}.md"
        
        # Update file content
        content = request.file_path.read_text(encoding="utf-8")
        content = content.replace(
            "status: pending",
            f"status: approved\napproved_at: {datetime.now().isoformat()}",
        )
        if notes:
            content += f"\n\n## Approval Notes\n{notes}\n"
        
        new_path.write_text(content, encoding="utf-8")
        
        # Remove old file if different path
        if request.file_path != new_path:
            request.file_path.unlink(missing_ok=True)
        
        request.file_path = new_path
        request.status = "approved"
        
        self.logger.info(f"Approved request: {request_id}")
        return True
    
    def reject_request(
        self,
        request_id: str,
        reason: str,
    ) -> bool:
        """
        Reject a request (move to Rejected folder).
        
        Args:
            request_id: ID of the request to reject
            reason: Reason for rejection
            
        Returns:
            True if successful
        """
        request = self._find_request(request_id)
        if not request:
            self.logger.error(f"Request not found: {request_id}")
            return False
        
        # Move file to rejected folder
        new_path = self.rejected_folder / f"{request_id}.md"
        
        # Update file content
        content = request.file_path.read_text(encoding="utf-8")
        content = content.replace(
            "status: pending",
            f"status: rejected\nrejected_at: {datetime.now().isoformat()}",
        )
        content += f"\n\n## Rejection Reason\n{reason}\n"
        
        new_path.write_text(content, encoding="utf-8")
        
        # Remove old file if different path
        if request.file_path != new_path:
            request.file_path.unlink(missing_ok=True)
        
        request.file_path = new_path
        request.status = "rejected"
        
        self.logger.info(f"Rejected request: {request_id} - {reason}")
        return True
    
    def archive_request(
        self,
        request: ApprovalRequest,
        execution_result: Optional[dict] = None,
    ) -> bool:
        """
        Archive a processed request to Done/Approvals.
        
        Args:
            request: The request to archive
            execution_result: Optional execution results
            
        Returns:
            True if successful
        """
        archive_path = self.archive_folder / f"{request.id}.md"
        
        # Update content with execution result
        content = request.file_path.read_text(encoding="utf-8")
        
        if execution_result:
            result_section = "\n\n## Execution Result\n"
            for key, value in execution_result.items():
                result_section += f"- **{key}**: {value}\n"
            result_section += f"\n*Archived at: {datetime.now().isoformat()}*\n"
            content += result_section
        
        archive_path.write_text(content, encoding="utf-8")
        
        # Remove from current folder
        request.file_path.unlink(missing_ok=True)
        request.file_path = archive_path
        
        # Remove from cache
        self._request_cache.pop(request.id, None)
        
        self.logger.info(f"Archived request: {request.id}")
        return True
    
    def check_expired(self) -> list[ApprovalRequest]:
        """
        Check for expired pending requests.
        
        Returns:
            List of expired requests
        """
        expired = []
        
        for request in self.get_pending():
            if request.is_expired():
                expired.append(request)
                self.logger.warning(f"Request expired: {request.id}")
        
        return expired
    
    def expire_request(self, request: ApprovalRequest) -> bool:
        """
        Mark a request as expired.
        
        Args:
            request: The expired request
            
        Returns:
            True if successful
        """
        # Move to rejected folder
        new_path = self.rejected_folder / f"{request.id}_EXPIRED.md"
        
        content = request.file_path.read_text(encoding="utf-8")
        content = content.replace(
            "status: pending",
            f"status: expired\nexpired_at: {datetime.now().isoformat()}",
        )
        content += "\n\n## Status\n*This request expired automatically*\n"
        
        new_path.write_text(content, encoding="utf-8")
        request.file_path.unlink(missing_ok=True)
        request.file_path = new_path
        request.status = "expired"
        
        self.logger.info(f"Expired request archived: {request.id}")
        return True
    
    def _find_request(self, request_id: str) -> Optional[ApprovalRequest]:
        """Find a request by ID in cache or by scanning."""
        # Check cache first
        if request_id in self._request_cache:
            return self._request_cache[request_id]
        
        # Scan all folders
        for folder, status in [
            (self.pending_folder, "pending"),
            (self.approved_folder, "approved"),
            (self.rejected_folder, "rejected"),
        ]:
            for request in self._scan_folder(folder, status):
                if request.id == request_id:
                    return request
        
        return None
    
    def get_statistics(self) -> dict:
        """
        Get approval request statistics.
        
        Returns:
            Dict with counts by status
        """
        return {
            "pending": len(self.get_pending()),
            "approved": len(self.get_approved()),
            "rejected": len(list(self.rejected_folder.glob("*.md"))) if self.rejected_folder.exists() else 0,
            "total_processed": len(list(self.archive_folder.glob("*.md"))) if self.archive_folder.exists() else 0,
        }
