"""
Agent base class and execution engine for AI Relay.
"""
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any, Callable
from abc import ABC, abstractmethod
import json

from sqlalchemy.orm import Session
from backend.models import AgentRunModel, ExecutionLogModel
from .tools import WORKSPACE_TOOLS


class Agent(ABC):
    """Base class for AI Relay agents."""
    
    def __init__(self, name: str, instructions: Optional[str] = None):
        self.agent_id = str(uuid.uuid4())
        self.name = name
        self.instructions = instructions or ""
        self.model_name: Optional[str] = None
    
    @abstractmethod
    async def execute_task(self, task_content: str, tools: List[Callable]) -> Dict[str, Any]:
        """Execute a task and return the result."""
        pass
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "instructions": self.instructions,
            "model_name": self.model_name,
        }


class ToolCall:
    """Represents a tool call with result."""
    
    def __init__(self, name: str, arguments: Dict[str, Any], result: Any):
        self.name = name
        self.arguments = arguments
        self.result = result
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "arguments": self.arguments,
            "result": self.result if not isinstance(self.result, str) else self.result[:500] + "...",
            "status": "success" if not getattr(self.result, 'status', True) else 'error',
        }


class AgentEngine:
    """Manages agent execution with tool support."""
    
    def __init__(self, db: Session):
        self.db = db
    
    async def create_agent(
        self,
        name: str,
        instructions: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> Agent:
        """Create and initialize a new agent."""
        from backend.tools import WORKSPACE_TOOLS
        
        agent = type('Agent', (Agent,), {
            'execute_task': self._make_agent_executor(instructions)
        })(name=name, instructions=instructions)
        
        from .main import OLLAMA_MODEL as DEFAULT_MODEL
        agent.model_name = model_name or os.getenv("OLLAMA_MODEL", DEFAULT_MODEL)
        
        return agent
    
    def _make_agent_executor(self, instructions: str):
        """Create a closure for the agent's task executor."""
        async def execute_task(task_content: str, tools: List[Callable] = None) -> Dict[str, Any]:
            if tools is None:
                tools = WORKSPACE_TOOLS
            
            # Simple single-shot execution - TODO: implement multi-turn planning
            prompt = f"""You are an AI assistant. Here's your instructions:

{instructions}

TASK TO COMPLETE:
=====================
{task_content}

Use the available tools if necessary. Return your final answer.
"""
            
            # Direct LLM call for now - TODO: integrate with tool planning loop
            try:
                import ollama
                
                response = ollama.generate(
                    model=tools[0].model_name if hasattr(tools[0], 'model_name') else os.getenv("OLLAMA_MODEL", DEFAULT_MODEL),
                    prompt=prompt,
                    stream=False,
                )
                
                return {
                    "status": "success",
                    "task_content": task_content[:500] if len(task_content) > 500 else task_content,
                    "result": response['response'],
                }
            except Exception as e:
                return {
                    "status": "error",
                    "error_message": str(e),
                }
        
        return execute_task
    
    async def execute_with_logging(
        self,
        agent: Agent,
        task_content: str,
        project_id: Optional[str] = None,
        agent_task_id: Optional[str] = None,
        log_execution: bool = True,
    ) -> Dict[str, Any]:
        """Execute a task and optionally log the execution."""
        
        result = await agent.execute_task(task_content)
        
        if log_execution and self.db:
            try:
                log_entry = ExecutionLogModel(
                    agent_id=agent.agent_id,
                    project_id=project_id,
                    agent_task_id=agent_task_id,
                    action_type="task_execute",
                    description=f"Executed task: {task_content[:100]}",
                    details=json.dumps(result),
                )
                self.db.add(log_entry)
                self.db.commit()
            except Exception:
                pass  # Ignore logging errors
        
        return result
    
    async def execute_tool_call(self, tool_name: str, arguments: Dict[str, Any], db: Optional[Session] = None) -> Dict[str, Any]:
        """Execute a specific tool call."""
        
        for tool in WORKSPACE_TOOLS:
            if tool.name == tool_name:
                try:
                    result = await tool.execute(**arguments)
                    
                    if db:
                        log_entry = ExecutionLogModel(
                            action_type=f"tool_{tool_name}",
                            description=f"Executed {tool_name}: {json.dumps(arguments)[:200]}",
                            details=json.dumps(result),
                        )
                        db.add(log_entry)
                        db.commit()
                    
                    return result
                    
                except Exception as e:
                    return {
                        "status": "error",
                        "message": str(e),
                    }
        
        return {
            "status": "error",
            "message": f"Unknown tool: {tool_name}",
        }
