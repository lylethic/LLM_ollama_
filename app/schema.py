from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel, Field

ToolName = Literal[
    "open_app",
    "close_app",
    "find_file",
    "open_file",
    "delete_file",
    "web_search",
    "ask_clarify",
]

class ToolCall(BaseModel):
    tool: ToolName
    args: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.8, ge=0, le=1)
    note: Optional[str] = None
