"""
Task Classification Skill

Routes tasks to appropriate categories with priority and effort estimation.
"""

from ..core.skill_base import Skill, SkillResult, SkillDefinition


class TaskClassificationSkill(Skill):
    """
    Skill: Task Classification
    
    Purpose: Route tasks to appropriate categories
    Inputs: task_description, context
    Outputs: category, priority, estimated_effort
    Trigger: New task identified from any source
    """
    
    def get_definition(self) -> SkillDefinition:
        return SkillDefinition(
            name="Task_Classification_Skill",
            purpose="Route tasks to appropriate categories with priority and effort",
            inputs=["task_description", "context"],
            outputs=["category", "priority", "estimated_effort", "assignee"],
            trigger="New task identified from email, document, or manual entry",
        )
    
    def execute(
        self,
        task_description: str,
        context: str = "",
    ) -> SkillResult:
        """
        Execute task classification.
        
        Args:
            task_description: Description of the task
            context: Additional context (source, related info)
            
        Returns:
            SkillResult with classification
        """
        # Validate inputs
        is_valid, error = self.validate_inputs(
            task_description=task_description, context=context
        )
        if not is_valid:
            return SkillResult(success=False, output=None, error=error)
        
        # Build prompt for Qwen
        prompt = f"""
Classify this task:

TASK: {task_description}

CONTEXT: {context[:500] if context else "No additional context"}

Classify into:
1. Category: engineering, design, marketing, operations, admin, meeting, research, other
2. Priority: critical, high, medium, low
3. Estimated Effort: minutes/hours/days (e.g., "2 hours", "3 days")
4. Assignee Suggestion: specific role or "unassigned"
5. Dependencies: any prerequisites

Respond in JSON format:
{{
    "category": "...",
    "priority": "...",
    "estimated_effort": "...",
    "assignee_suggestion": "...",
    "dependencies": ["dep 1", ...] or [],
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
                            "category": {"type": "string"},
                            "priority": {"type": "string"},
                            "estimated_effort": {"type": "string"},
                            "assignee_suggestion": {"type": "string"},
                            "dependencies": {"type": "array", "items": {"type": "string"}},
                            "confidence": {"type": "number"},
                            "reasoning": {"type": "string"},
                        },
                        "required": [
                            "category",
                            "priority",
                            "estimated_effort",
                            "assignee_suggestion",
                        ],
                    }
                )
            else:
                # Fallback classification
                result = self._fallback_classify(task_description, context)
            
            return SkillResult(
                success=True,
                output=result,
                confidence=result.get("confidence", 0.75),
                metadata={
                    "task_description": task_description,
                    "context_length": len(context),
                }
            )
            
        except Exception as e:
            return SkillResult(
                success=False,
                output=None,
                error=str(e),
                confidence=0.0,
            )
    
    def _fallback_classify(self, task_description: str, context: str) -> dict:
        """Simple rule-based fallback classification."""
        desc_lower = task_description.lower()

        # Category detection (order matters - more specific first)
        if any(w in desc_lower for w in ["meeting", "schedule", "calendar", "sync"]):
            category = "meeting"
        elif any(w in desc_lower for w in ["code", "develop", "implement", "bug", "fix"]):
            category = "engineering"
        elif any(w in desc_lower for w in ["design", "mockup", "ui", "ux", "visual"]):
            category = "design"
        elif any(w in desc_lower for w in ["campaign", "content", "social", "pr"]):
            category = "marketing"
        elif any(w in desc_lower for w in ["research", "analyze", "investigate"]):
            category = "research"
        else:
            category = "other"
        
        # Priority detection
        if any(w in desc_lower for w in ["urgent", "asap", "critical", "blocker"]):
            priority = "critical"
        elif any(w in desc_lower for w in ["important", "high", "priority"]):
            priority = "high"
        elif any(w in desc_lower for w in ["low", "minor", "nice to have"]):
            priority = "low"
        else:
            priority = "medium"
        
        # Effort estimation (very rough heuristic)
        if len(task_description) < 50:
            effort = "30 minutes"
        elif len(task_description) < 200:
            effort = "1-2 hours"
        else:
            effort = "Half day"
        
        return {
            "category": category,
            "priority": priority,
            "estimated_effort": effort,
            "assignee_suggestion": "unassigned",
            "dependencies": [],
            "confidence": 0.5,
            "reasoning": "Rule-based fallback classification",
        }
