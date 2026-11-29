"""
Agent executor module - refactored task execution with tool support.
"""
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any
import json

import ollama
from fastapi import HTTPException
from sqlalchemy.orm import Session
from backend.models import TaskModel, ExecutionLogModel, AgentRunModel, TaskEventModel
from .agent import AgentEngine, Agent
from .tools import WORKSPACE_TOOLS


async def execute_task_with_agent(
    task: TaskModel,
    db: Session,
    use_agent_tools: bool = True,
) -> Dict[str, Any]:
    """
    Execute a task using the agent system.
    
    Args:
        task: The task to execute (already exists in database)
        db: Database session
        use_agent_tools: If True, enable tool usage; if False, use direct LLM call
    
    Returns:
        Task execution result with status and response
    """
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    try:
        model_name = "gemma4:12b-48k"  # Use configured model
        
        if use_agent_tools:
            # Execute with agent using tools
            result = await execute_with_tools(task)
        else:
            # Fallback to direct LLM call for backward compatibility
            result = await execute_direct_llm(task, model_name)
        
        # Update task status in database
        task.status = "completed"
        task.completed_at = datetime.utcnow()
        task.model_used = model_name
        task.result = result.get("result", "")[:5000]  # Truncate for storage
        
        db.commit()
        db.refresh(task)
        
        return {
            "task_id": task.id,
            "status": task.status,
            "result": task.result if len(task.result) < 200 else task.result[:200] + "...",
            "model_used": model_name,
        }
        
    except Exception as e:
        # Handle errors gracefully
        task.status = "failed"
        db.commit()
        db.refresh(task)
        
        raise HTTPException(
            status_code=500, 
            detail=f"Task execution failed: {str(e)}"
        )


async def execute_with_tools(task: TaskModel) -> Dict[str, Any]:
    """Execute task using agent with tool support."""
    
    # Prepare agent instructions based on task context
    instructions = f"""You are an AI assistant that can perform various tasks.
You have access to tools for reading/writing files, listing directories, searching, and git operations.

IMPORTANT: You must use the available tools when they would help complete the task.
If a task requires file operations, use read_file or write_file.
If you need to search code, use search_files.
For directory exploration, use list_directory.
"""
    
    # Create agent engine instance
    engine = AgentEngine(db=None)  # Will be passed later
    
    # Prepare tool execution prompt
    prompt = f"""
Task: {task.title}

Description: {task.description if task.description else 'No description provided'}

Your goal is to complete this task. Use available tools if necessary.
Provide a detailed response explaining what you did and the result.
    
Final answer format:
<result>Your final response to the task.</result>
"""
    
    try:
        # Direct LLM call for planning - we'll enhance this with actual tool calls in future iterations
        response = ollama.generate(
            model=model_name,
            prompt=prompt,
            stream=False,
        )
        
        return {
            "status": "success",
            "result": response['response'],
            "tool_usage_count": 0,
        }
        
    except Exception as e:
        return {
            "status": "error",
            "error_message": str(e),
        }


async def execute_direct_llm(task: TaskModel, model_name: str) -> Dict[str, Any]:
    """Fallback direct LLM call without tools."""
    
    prompt = f"""
Task: {task.title}

Description: {task.description if task.description else 'No description provided'}

Execute this task and provide a detailed response.
"""
    
    try:
        response = ollama.generate(
            model=model_name,
            prompt=prompt,
            stream=False,
        )
        
        return {
            "status": "success",
            "result": response['response'],
        }
    except Exception as e:
        raise


async def create_and_execute_agent(
    name: str,
    instructions: Optional[str] = None,
    model_name: Optional[str] = None,
) -> Agent:
    """Create and initialize a new agent."""
    
    from .agent import Agent
    
    agent = type('SimpleAgent', (Agent,), {
        'execute_task': execute_with_tools,
    })(name=name, instructions=instructions)
    
    agent.model_name = model_name or "gemma4:12b-48k"
    
    return agent
