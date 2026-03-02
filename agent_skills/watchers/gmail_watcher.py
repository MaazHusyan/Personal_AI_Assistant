"""
Gmail Watcher - Monitors Gmail for new messages.

Supports:
- OAuth2 authentication (recommended)
- IMAP authentication (simpler setup)

Inherits from BaseWatcher for consistent pattern.
"""

import email
import imaplib
import time
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Callable
from dataclasses import dataclass

# Optional Gmail API dependencies
try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    GMAIL_API_AVAILABLE = True
except ImportError:
    GMAIL_API_AVAILABLE = False

from .base_watcher import BaseWatcher


@dataclass
class EmailMessage:
    """Parsed email message."""
    id: str
    subject: str
    sender: str
    body: str
    received_at: datetime
    labels: list[str]
    raw_data: Optional[dict] = None


class GmailWatcher(BaseWatcher):
    """
    Watches Gmail inbox for new messages.
    
    Usage with OAuth2:
        watcher = GmailWatcher(
            vault_path="/path/to/vault",
            credentials_path="credentials.json"
        )
        watcher.setup_oauth()
        watcher.run()
    
    Usage with IMAP:
        watcher = GmailWatcher(
            vault_path="/path/to/vault",
            email_address="user@gmail.com",
            app_password="app-password"
        )
        watcher.run()
    """
    
    SCOPES = [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.send",
    ]
    
    def __init__(
        self,
        vault_path: Path | str,
        check_interval: int = 60,
        credentials_path: Optional[str] = None,
        email_address: Optional[str] = None,
        app_password: Optional[str] = None,
    ):
        """
        Initialize Gmail watcher.
        
        Args:
            vault_path: Path to Obsidian vault
            check_interval: Seconds between checks
            credentials_path: Path to OAuth2 credentials.json
            email_address: Gmail address (for IMAP)
            app_password: Gmail app password (for IMAP)
        """
        super().__init__(vault_path, check_interval)
        
        self.credentials_path = credentials_path
        self.email_address = email_address
        self.app_password = app_password
        
        self.gmail_service = None
        self._use_api = False
        self._imap_connection: Optional[imaplib.IMAP4_SSL] = None
        
        # Determine auth method
        if credentials_path:
            self._auth_method = "oauth"
        elif email_address and app_password:
            self._auth_method = "imap"
        else:
            self._auth_method = None
            self.logger.warning("No authentication method configured")
    
    def setup_oauth(self, token_path: str = "token.json") -> bool:
        """
        Set up OAuth2 authentication.
        
        Args:
            token_path: Path to store/retrieve OAuth token
            
        Returns:
            True if successful
        """
        if not GMAIL_API_AVAILABLE:
            self.logger.error(
                "Gmail API libraries not installed. "
                "Run: uv add google-auth google-auth-oauthlib google-api-python-client"
            )
            return False
        
        if not self.credentials_path:
            self.logger.error("credentials_path not provided")
            return False
        
        creds = None
        token_file = Path(token_path)
        creds_file = Path(self.credentials_path)
        
        # Load existing token
        if token_file.exists():
            creds = Credentials.from_authorized_user_file(token_file, self.SCOPES)
        
        # Refresh or get new credentials
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            elif creds_file.exists():
                flow = InstalledAppFlow.from_client_secrets_file(
                    creds_file, self.SCOPES
                )
                creds = flow.run_local_server(port=0)
            else:
                self.logger.error(f"Credentials file not found: {self.credentials_path}")
                return False
            
            # Save token
            token_file.write_text(creds.to_json())
        
        # Build service
        self.gmail_service = build("gmail", "v1", credentials=creds)
        self._use_api = True
        self.logger.info("Gmail OAuth2 authentication successful")
        return True
    
    def setup_imap(self) -> bool:
        """
        Set up IMAP authentication.
        
        Returns:
            True if successful
        """
        if not self.email_address or not self.app_password:
            self.logger.error("email_address and app_password required for IMAP")
            return False
        
        try:
            self._imap_connection = imaplib.IMAP4_SSL("imap.gmail.com")
            self._imap_connection.login(self.email_address, self.app_password)
            self.logger.info("Gmail IMAP authentication successful")
            return True
        except Exception as e:
            self.logger.error(f"IMAP authentication failed: {e}")
            return False
    
    def check_for_updates(self) -> list[EmailMessage]:
        """
        Check for new emails since last check.
        
        Returns:
            List of new EmailMessage objects
        """
        if self._use_api and self.gmail_service:
            return self._check_gmail_api()
        else:
            return self._check_imap()
    
    def _check_gmail_api(self) -> list[EmailMessage]:
        """Fetch new emails using Gmail API."""
        new_emails = []
        
        try:
            # List messages in INBOX
            results = self.gmail_service.users().messages().list(
                userId="me",
                labelIds=["INBOX"],
                maxResults=50,
            ).execute()
            
            messages = results.get("messages", [])
            
            for msg in messages:
                # Get message details
                msg_detail = self.gmail_service.users().messages().get(
                    userId="me",
                    id=msg["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                ).execute()
                
                # Parse received time
                received_at = datetime.fromtimestamp(
                    int(msg_detail["internalDate"]) / 1000
                )
                
                # Skip if before last check
                if self._last_check and received_at < self._last_check:
                    continue
                
                # Skip if already processed
                if self._is_duplicate(msg["id"]):
                    continue
                
                # Get full message
                full_msg = self.gmail_service.users().messages().get(
                    userId="me",
                    id=msg["id"],
                    format="full",
                ).execute()
                
                # Parse headers
                headers = {
                    h["name"]: h["value"]
                    for h in full_msg["payload"]["headers"]
                }
                
                # Extract body
                body = self._extract_body_api(full_msg)
                
                email_obj = EmailMessage(
                    id=msg["id"],
                    subject=headers.get("Subject", ""),
                    sender=headers.get("From", ""),
                    body=body,
                    received_at=received_at,
                    labels=full_msg.get("labelIds", []),
                    raw_data=full_msg,
                )
                new_emails.append(email_obj)
                
                # Mark as processed
                self._mark_processed(msg["id"])
            
            self._last_check = datetime.now()
            
        except Exception as e:
            self.logger.error(f"Gmail API error: {e}")
        
        return new_emails
    
    def _check_imap(self) -> list[EmailMessage]:
        """Fetch new emails using IMAP."""
        new_emails = []
        
        try:
            # Reconnect if needed
            if not self._imap_connection:
                self._imap_connection = imaplib.IMAP4_SSL("imap.gmail.com")
                self._imap_connection.login(self.email_address, self.app_password)
            
            self._imap_connection.select("inbox")
            
            # Search for all messages
            _, message_ids = self._imap_connection.search(None, "ALL")
            ids = message_ids[0].split()
            
            # Process last 20 messages
            for msg_id in ids[-20:]:
                msg_id_str = msg_id.decode()
                
                # Skip if already processed
                if self._is_duplicate(msg_id_str):
                    continue
                
                # Fetch message
                _, msg_data = self._imap_connection.fetch(msg_id, "(RFC822)")
                raw_email = email.message_from_bytes(msg_data[0][1])
                
                # Parse date
                date_str = raw_email.get("Date", "")
                try:
                    received_at = email.utils.parsedate_to_datetime(date_str)
                except Exception:
                    received_at = datetime.now()
                
                # Skip if before last check
                if self._last_check and received_at < self._last_check:
                    continue
                
                # Extract body
                body = self._extract_body_imap(raw_email)
                
                email_obj = EmailMessage(
                    id=msg_id_str,
                    subject=raw_email.get("Subject", ""),
                    sender=raw_email.get("From", ""),
                    body=body,
                    received_at=received_at,
                    labels=[],
                )
                new_emails.append(email_obj)
                
                # Mark as processed
                self._mark_processed(msg_id_str)
            
            self._last_check = datetime.now()
            
        except Exception as e:
            self.logger.error(f"IMAP error: {e}")
            self._imap_connection = None  # Force reconnect
        
        return new_emails
    
    def _extract_body_api(self, msg_data: dict) -> str:
        """Extract plain text body from Gmail API message."""
        body = ""
        
        if "parts" in msg_data["payload"]:
            for part in msg_data["payload"]["parts"]:
                if part["mimeType"] == "text/plain" and "body" in part:
                    import base64
                    body = base64.urlsafe_b64decode(part["body"]["data"]).decode()
                    break
        elif "body" in msg_data["payload"]:
            import base64
            body = base64.urlsafe_b64decode(msg_data["payload"]["body"]["data"]).decode()
        
        return body
    
    def _extract_body_imap(self, email_message) -> str:
        """Extract plain text body from IMAP message."""
        body = ""
        
        if email_message.is_multipart():
            for part in email_message.walk():
                if part.get_content_type() == "text/plain":
                    try:
                        body = part.get_payload(decode=True).decode()
                        break
                    except Exception:
                        pass
        else:
            try:
                body = email_message.get_payload(decode=True).decode()
            except Exception:
                pass
        
        return body
    
    def create_action_file(self, email_msg: EmailMessage) -> Path:
        """
        Create markdown file for an email.
        
        Args:
            email_msg: EmailMessage object
            
        Returns:
            Path to created file
        """
        timestamp = email_msg.received_at.strftime("%Y-%m-%d %H:%M:%S")
        
        content = f"""# Email: {email_msg.subject}

**From**: {email_msg.sender}
**Received**: {timestamp}
**Labels**: {", ".join(email_msg.labels) if email_msg.labels else "None"}

---

## Content

{email_msg.body}

---

## AI Processing

*Pending classification by Email_Triage_Skill*
"""
        
        # Generate filename
        filename = self.generate_filename(
            prefix="EMAIL",
            unique_id=f"{email_msg.id}_{email_msg.subject[:30]}",
        )
        
        # Create file in inbox
        file_path = self.create_markdown_file(
            folder="inbox",
            filename=filename,
            content=content,
            metadata={
                "type": "email",
                "email_id": email_msg.id,
                "sender": email_msg.sender,
                "subject": email_msg.subject,
                "received_at": email_msg.received_at,
                "labels": email_msg.labels,
                "processed": False,
            },
        )
        
        self.logger.info(f"Email written to vault: {file_path}")
        return file_path
    
    def _handle_error(self, error: Exception) -> None:
        """Handle errors with reconnection logic."""
        if "IMAP" in str(type(error).__name__):
            self.logger.info("Attempting IMAP reconnect...")
            self._imap_connection = None
            time.sleep(self.retry_delay)
            self.setup_imap()
    
    def stop(self) -> None:
        """Stop watcher and cleanup connections."""
        super().stop()
        
        if self._imap_connection:
            try:
                self._imap_connection.logout()
            except Exception:
                pass
            self._imap_connection = None
        
        self.logger.info("Gmail watcher stopped")
    
    def send_email(
        self,
        to: str,
        subject: str,
        body: str,
        cc: Optional[str] = None,
    ) -> bool:
        """
        Send an email via Gmail API.
        
        Args:
            to: Recipient email address
            subject: Email subject
            body: Email body (plain text)
            cc: Optional CC recipient
            
        Returns:
            True if sent successfully
        """
        if not self._use_api or not self.gmail_service:
            self.logger.error("Gmail API not available for sending")
            return False
        
        try:
            import base64
            from email.mime.text import MIMEText
            
            # Create message
            message = MIMEText(body)
            message["to"] = to
            message["subject"] = subject
            message["from"] = self.email_address or "me"
            
            if cc:
                message["cc"] = cc
            
            # Encode message
            raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
            
            # Send via API
            sent_message = self.gmail_service.users().messages().send(
                userId="me",
                body={"raw": raw_message}
            ).execute()
            
            self.logger.info(f"Email sent to {to}: {sent_message['id']}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to send email: {e}")
            return False
