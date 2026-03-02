"""
Base class for all Agent Skills.

Every skill must inherit from this base class.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional


@dataclass
class SkillResult:
    """Standardized result from a skill execution."""
    
    success: bool
    output: Any
    error: Optional[str] = None
    confidence: float = 1.0
    metadata: dict = field(default_factory=dict)
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}
        self.metadata["timestamp"] = datetime.now().isoformat()
        self.metadata["success"] = self.success


@dataclass
class SkillDefinition:
    """Metadata describing a skill."""
    
    name: str
    purpose: str
    inputs: list[str]
    outputs: list[str]
    trigger: str
    version: str = "1.0.0"


class Skill(ABC):
    """
    Abstract base class for all Agent Skills.
    
    Each skill must implement:
    - execute(): The main logic
    - get_definition(): Metadata about the skill
    """
    
    def __init__(self, vault_client, qwen_client=None):
        """
        Initialize a skill.
        
        Args:
            vault_client: VaultClient instance for read/write operations
            qwen_client: Optional QwenClient for LLM calls
        """
        self.vault_client = vault_client
        self.qwen_client = qwen_client
    
    @abstractmethod
    def execute(self, **kwargs) -> SkillResult:
        """
        Execute the skill with the given inputs.
        
        Args:
            **kwargs: Skill-specific inputs
            
        Returns:
            SkillResult with success status and output
        """
        pass
    
    @abstractmethod
    def get_definition(self) -> SkillDefinition:
        """Return the skill's definition metadata."""
        pass
    
    def validate_inputs(self, **kwargs) -> tuple[bool, Optional[str]]:
        """
        Validate that required inputs are provided.
        
        Returns:
            (is_valid, error_message)
        """
        definition = self.get_definition()
        missing = [inp for inp in definition.inputs if inp not in kwargs]
        
        if missing:
            return False, f"Missing required inputs: {missing}"
        return True, None
    
    def log_execution(self, inputs: dict, result: SkillResult) -> None:
        """Log skill execution for traceability."""
        log_entry = f"""
## Skill Execution Log

**Skill**: {self.get_definition().name}
**Timestamp**: {datetime.now().isoformat()}
**Success**: {result.success}
**Confidence**: {result.confidence}

### Inputs
```json
{inputs}
```

### Output
```json
{result.output if isinstance(result.output, (dict, list)) else str(result.output)}
```

---
"""
        # Append to a log file in Done folder
        log_path = self.vault_client.config.done_path / "skill_execution_log.md"
        existing = self.vault_client.read(log_path) or ""
        self.vault_client.write(log_path, existing + log_entry)
