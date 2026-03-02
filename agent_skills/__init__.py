"""
AI Employee - Agent Skills Architecture

Each skill is a reusable, deterministic capability with:
- Clear purpose
- Defined inputs
- Deterministic outputs
"""

from .skills.email_triage import EmailTriageSkill
from .skills.document_summarization import DocumentSummarizationSkill
from .skills.task_classification import TaskClassificationSkill

__all__ = [
    "EmailTriageSkill",
    "DocumentSummarizationSkill", 
    "TaskClassificationSkill",
]

__version__ = "1.0.0"
