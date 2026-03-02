"""
Document Summarization Skill

Generates concise summaries of documents.
"""

from ..core.skill_base import Skill, SkillResult, SkillDefinition


class DocumentSummarizationSkill(Skill):
    """
    Skill: Document Summarization
    
    Purpose: Generate concise summaries of documents
    Inputs: document_text, document_title
    Outputs: summary (3-5 bullet points), key_decisions_required
    Trigger: New document detected in Inbox
    """
    
    def get_definition(self) -> SkillDefinition:
        return SkillDefinition(
            name="Document_Summarization_Skill",
            purpose="Generate concise summaries of documents",
            inputs=["document_text", "document_title"],
            outputs=["summary", "key_decisions_required"],
            trigger="New document detected in Inbox folder",
        )
    
    def execute(
        self,
        document_text: str,
        document_title: str = "Untitled",
    ) -> SkillResult:
        """
        Execute document summarization.
        
        Args:
            document_text: Full text content of the document
            document_title: Optional title/filename
            
        Returns:
            SkillResult with summary
        """
        # Validate inputs
        is_valid, error = self.validate_inputs(
            document_text=document_text, document_title=document_title
        )
        if not is_valid:
            return SkillResult(success=False, output=None, error=error)
        
        # Truncate if too long (token limit consideration)
        truncated_text = document_text[:8000]
        
        # Build prompt for Qwen
        prompt = f"""
Summarize this document:

TITLE: {document_title}

CONTENT:
{truncated_text}

Provide:
1. A 3-5 bullet point summary
2. Any key decisions or actions required from the reader
3. Document type classification

Respond in JSON format:
{{
    "summary": ["bullet 1", "bullet 2", "bullet 3"],
    "key_decisions_required": ["decision 1", ...] or [],
    "document_type": "report|memo|spec|email|other",
    "confidence": 0.0-1.0
}}
"""
        
        try:
            if self.qwen_client:
                result = self.qwen_client.extract_json(
                    prompt,
                    schema={
                        "type": "object",
                        "properties": {
                            "summary": {"type": "array", "items": {"type": "string"}},
                            "key_decisions_required": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                            "document_type": {"type": "string"},
                            "confidence": {"type": "number"},
                        },
                        "required": ["summary", "key_decisions_required", "document_type"],
                    }
                )
            else:
                # Fallback: extractive summary
                result = self._fallback_summarize(document_text, document_title)
            
            return SkillResult(
                success=True,
                output=result,
                confidence=result.get("confidence", 0.7),
                metadata={
                    "document_title": document_title,
                    "original_length": len(document_text),
                }
            )
            
        except Exception as e:
            return SkillResult(
                success=False,
                output=None,
                error=str(e),
                confidence=0.0,
            )
    
    def _fallback_summarize(self, document_text: str, document_title: str) -> dict:
        """Simple extractive fallback summary."""
        # Split into sentences (simplified)
        sentences = [
            s.strip()
            for s in document_text.replace("\n", " ").split(".")
            if len(s.strip()) > 20
        ][:5]
        
        summary = [s + "." for s in sentences[:3]]
        
        # Detect potential action items
        action_keywords = ["must", "should", "need to", "action", "decide", "review"]
        decisions = []
        for sentence in sentences:
            if any(kw in sentence.lower() for kw in action_keywords):
                decisions.append(sentence.strip() + ".")
        
        return {
            "summary": summary,
            "key_decisions_required": decisions[:3],
            "document_type": "other",
            "confidence": 0.5,
        }
