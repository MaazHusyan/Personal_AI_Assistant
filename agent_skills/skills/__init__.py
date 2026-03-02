"""Skills package initialization."""

from .email_triage import EmailTriageSkill
from .document_summarization import DocumentSummarizationSkill
from .task_classification import TaskClassificationSkill
from .email_send import EmailSendSkill

__all__ = [
    "EmailTriageSkill",
    "DocumentSummarizationSkill",
    "TaskClassificationSkill",
    "EmailSendSkill",
]
