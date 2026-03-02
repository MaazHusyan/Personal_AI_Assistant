"""
Email Triage Skill

Classifies incoming emails by urgency and topic.
"""

from ..core.skill_base import Skill, SkillResult, SkillDefinition
from ..core.qwen_client import QwenClient


class EmailTriageSkill(Skill):
    """
    Skill: Email Triage
    
    Purpose: Classify incoming emails by urgency and topic
    Inputs: subject, body, sender
    Outputs: priority, category, suggested_action
    Trigger: New email detected
    """
    
    def get_definition(self) -> SkillDefinition:
        return SkillDefinition(
            name="Email_Triage_Skill",
            purpose="Classify incoming emails by urgency and topic",
            inputs=["subject", "body", "sender"],
            outputs=["priority", "category", "suggested_action"],
            trigger="New email detected in Gmail inbox",
        )
    
    def execute(
        self,
        subject: str,
        body: str,
        sender: str,
    ) -> SkillResult:
        """
        Execute email triage classification.
        
        Args:
            subject: Email subject line
            body: Email body content
            sender: Sender email address/name
            
        Returns:
            SkillResult with classification
        """
        # Validate inputs
        is_valid, error = self.validate_inputs(
            subject=subject, body=body, sender=sender
        )
        if not is_valid:
            return SkillResult(success=False, output=None, error=error)
        
        # Build prompt for Qwen
        prompt = f"""
Analyze this email and classify it:

FROM: {sender}
SUBJECT: {subject}

BODY:
{body[:2000]}  # Truncate to avoid token limits

Classify into:
1. Priority: urgent, high, normal, low
2. Category: action_required, information, meeting, question, spam, other
3. Suggested Action: specific next step or "file_for_reference"

Respond in JSON format:
{{
    "priority": "...",
    "category": "...",
    "suggested_action": "...",
    "confidence": 0.0-1.0,
    "reasoning": "brief explanation"
}}
"""
        
        try:
            if self.qwen_client:
                result = self.qwen_client.extract_json(
                    prompt,
                    schema={
                        "type": "object",
                        "properties": {
                            "priority": {"type": "string"},
                            "category": {"type": "string"},
                            "suggested_action": {"type": "string"},
                            "confidence": {"type": "number"},
                            "reasoning": {"type": "string"},
                        },
                        "required": ["priority", "category", "suggested_action"],
                    }
                )
            else:
                # Fallback classification without Qwen
                result = self._fallback_classify(subject, body, sender)
            
            return SkillResult(
                success=True,
                output=result,
                confidence=result.get("confidence", 0.8),
                metadata={
                    "sender": sender,
                    "subject": subject,
                }
            )
            
        except Exception as e:
            return SkillResult(
                success=False,
                output=None,
                error=str(e),
                confidence=0.0,
            )
    
    def _fallback_classify(self, subject: str, body: str, sender: str) -> dict:
        """Simple rule-based fallback classification."""
        subject_lower = subject.lower()
        body_lower = body.lower()
        
        # Priority detection
        if any(w in subject_lower for w in ["urgent", "asap", "emergency", "critical"]):
            priority = "urgent"
        elif any(w in subject_lower for w in ["important", "priority", "deadline"]):
            priority = "high"
        elif any(w in subject_lower for w in ["meeting", "schedule", "calendar"]):
            priority = "normal"
        elif any(w in subject_lower for w in ["newsletter", "update", "notification"]):
            priority = "low"
        else:
            priority = "normal"
        
        # Category detection
        if any(w in body_lower for w in ["please review", "action needed", "approve"]):
            category = "action_required"
        elif any(w in subject_lower for w in ["meeting", "invite", "calendar"]):
            category = "meeting"
        elif "?" in subject or any(w in body_lower for w in ["question", "could you"]):
            category = "question"
        elif any(w in subject_lower for w in ["unsubscribe", "newsletter"]):
            category = "spam"
        else:
            category = "information"
        
        # Suggested action
        if category == "action_required":
            suggested_action = "Move to Needs_Action for review"
        elif category == "meeting":
            suggested_action = "Add to calendar, file reference"
        elif category == "question":
            suggested_action = "Draft response needed"
        elif category == "spam":
            suggested_action = "Archive or delete"
        else:
            suggested_action = "File for reference"
        
        return {
            "priority": priority,
            "category": category,
            "suggested_action": suggested_action,
            "confidence": 0.6,
            "reasoning": "Rule-based fallback classification",
        }
