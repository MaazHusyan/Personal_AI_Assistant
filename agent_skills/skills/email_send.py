"""
Email Send Skill

Sends emails via Gmail API with Human-in-the-Loop approval.

Usage:
    skill = EmailSendSkill(vault_client, gmail_watcher)
    
    # Create approval request (HITL)
    skill.request_send(
        to="client@example.com",
        subject="Project Update",
        body="Dear Client, ..."
    )
    
    # Human approves in Obsidian
    # System sends automatically after approval
"""

from ..core.skill_base import Skill, SkillResult, SkillDefinition
from ..core.approval import ApprovalManager


class EmailSendSkill(Skill):
    """
    Skill: Email Send
    
    Purpose: Send emails via Gmail API with approval workflow
    Inputs: to, subject, body, cc (optional)
    Outputs: Email sent or approval request created
    Trigger: Manual request or automated response
    """
    
    def get_definition(self) -> SkillDefinition:
        return SkillDefinition(
            name="Email_Send_Skill",
            purpose="Send emails via Gmail API with human approval",
            inputs=["to", "subject", "body"],
            outputs=["message_id", "status"],
            trigger="Email send request with approval",
        )
    
    def __init__(self, vault_client, gmail_watcher=None):
        super().__init__(vault_client, qwen_client=None)
        self.gmail_watcher = gmail_watcher
        self.approval_mgr = ApprovalManager(
            vault_path=vault_client.config.vault_root
        )
    
    def execute(
        self,
        to: str,
        subject: str,
        body: str,
        cc: str = None,
        skip_approval: bool = False,
    ) -> SkillResult:
        """
        Send an email.
        
        Args:
            to: Recipient email
            subject: Email subject
            body: Email body
            cc: Optional CC
            skip_approval: Skip HITL (dangerous!)
            
        Returns:
            SkillResult with send status
        """
        # Validate inputs
        is_valid, error = self.validate_inputs(
            to=to, subject=subject, body=body
        )
        if not is_valid:
            return SkillResult(success=False, output=None, error=error)
        
        # If skip_approval, send directly (for trusted senders)
        if skip_approval:
            return self._send_direct(to, subject, body, cc)
        
        # Default: Create approval request (HITL)
        return self._request_approval(to, subject, body, cc)
    
    def _send_direct(
        self,
        to: str,
        subject: str,
        body: str,
        cc: str = None,
    ) -> SkillResult:
        """Send email directly without approval."""
        if not self.gmail_watcher:
            return SkillResult(
                success=False,
                output=None,
                error="Gmail watcher not configured",
            )
        
        success = self.gmail_watcher.send_email(to, subject, body, cc)
        
        if success:
            return SkillResult(
                success=True,
                output={"status": "sent", "to": to, "subject": subject},
                confidence=1.0,
            )
        else:
            return SkillResult(
                success=False,
                output=None,
                error="Failed to send email",
            )
    
    def _request_approval(
        self,
        to: str,
        subject: str,
        body: str,
        cc: str = None,
    ) -> SkillResult:
        """Create approval request for email sending."""
        details = {
            "to": to,
            "subject": subject,
            "cc": cc or "None",
            "body_preview": body[:200] + "..." if len(body) > 200 else body,
        }
        
        request = self.approval_mgr.create_approval_request(
            action_type="send_email",
            details=details,
            priority="normal",
            metadata={
                "full_body": body,
                "skill": "Email_Send_Skill",
            }
        )
        
        return SkillResult(
            success=True,
            output={
                "status": "pending_approval",
                "request_id": request.id,
                "file": str(request.file_path),
            },
            confidence=1.0,
            metadata={
                "message": f"Approval request created: {request.file_path}"
            }
        )
    
    def send_approved_emails(self) -> list:
        """
        Check for approved emails and send them.
        
        Call this periodically to process approved emails.
        
        Returns:
            List of sent message IDs
        """
        sent_ids = []
        
        approved = self.approval_mgr.get_approved()
        
        for request in approved:
            if request.action_type != "send_email":
                continue
            
            # Extract email details
            to = request.details.get("to")
            subject = request.details.get("subject")
            body = request.metadata.get("full_body", "")
            cc = request.details.get("cc")
            
            if not to or not subject:
                continue
            
            # Send the email
            success = self._send_direct(to, subject, body, cc if cc != "None" else None)
            
            if success.success:
                sent_ids.append(success.output.get("message_id"))
                # Archive the request
                self.approval_mgr.archive_request(
                    request,
                    execution_result={"status": "sent"}
                )
        
        return sent_ids
