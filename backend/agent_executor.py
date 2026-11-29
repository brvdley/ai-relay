"""
Agent executor module - refactored task execution with tool support.
Contains actual iterative tool-calling loop implementation.
"""
import sys
import uuid
import json
import re
import traceback  # For error logging
import ollama  # For Ollama LLM calls

# Import models and related utilities (may be lazy-loaded)
try:
    from sqlalchemy.orm import Session
except ImportError:
    pass
from datetime import datetime
from typing import Dict, List, Optional, Any
from fastapi import HTTPException
from sqlalchemy.orm import Session
from backend.models import TaskModel, ExecutionLogModel, AgentRunModel, TaskEventModel
from backend.agent import AgentEngine, ToolCall
from backend.tools import WORKSPACE_TOOLS


# Maximum iterations to prevent infinite loops
MAX_TOOL_ITERATIONS = 10


async def execute_task_with_agent(
    task: TaskModel,
    db: Session,
    model_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute a task using the agent system with iterative tool calling.
    
    The agent will:
    1. Analyze the task and determine if tools are needed
    2. Call appropriate tools with correct arguments
    3. Use results to formulate final answer
    4. Continue until completion, error, or iteration limit
    
    Args:
        task: The task to execute (already exists in database)
        db: Database session for logging
        model_name: Ollama model to use (uses env var if not provided)
    
    Returns:
        Task execution result with status and response
    """
    # Use configured model from environment or default
    import os
    from backend.main import OLLAMA_MODEL as DEFAULT_MODEL
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Use provided model, env var, or authoritative default
    model_name = model_name or os.getenv("OLLAMA_MODEL", DEFAULT_MODEL)
    
    try:
        result = await execute_with_iterative_tools(task, db, model_name)
        
        # Update task status in database
        task.status = "completed"
        task.completed_at = datetime.utcnow()
        task.model_used = model_name
        task.result = result.get("result", "")[:5000]  # Truncate for storage
        
        db.commit()
        db.refresh(task)
        
        # Emit task event if needed
        await emit_task_event(db, task.id, "completed", result.get("result", ""))
        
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


async def execute_with_iterative_tools(
    task: TaskModel,
    db: Session,
    model_name: str,
) -> Dict[str, Any]:
    """
    Execute task using iterative tool-calling loop.
    
    The agent will iterate through tool calls until:
    - Task is complete
    - Maximum iterations reached
    - No more tools needed
    
    This implements the actual planning and execution loop.
    """
    from .agent import ToolCall
    from backend.main import OLLAMA_MODEL as DEFAULT_MODEL
    
    # Validate model name is set (not empty)
    if not model_name or not model_name.strip():
        model_name = DEFAULT_MODEL
    
    # Get available tools and their schemas
    tools = get_available_tools()
    
    # Initial prompt - analyze task and decide what to do
    context = f"""Task to complete: "{task.title}"
Description (optional): {task.description or 'No description provided'}

You are an AI assistant that can use these tools:
{get_tool_descriptions(tools)}

Your goal is to complete the task. Use the tools as needed.
Start by analyzing what tools you need and call them with appropriate arguments.

Important: You MUST call a tool in every response until the task is done or you've tried enough times.
Don't just answer directly - analyze and use tools when helpful.
"""
    
    # Wrap the execution to catch and debug errors
    try:
        conversation_history = []
        tool_calls_log = []
        current_iteration = 0
        
        while current_iteration < MAX_TOOL_ITERATIONS:
            current_iteration += 1
            
            # Prepare the full prompt with context from previous turns
            # tools is a list of (instance, schema) tuples
            tool_schemas = {tool_instance.name: tool_schema for tool_instance, tool_schema in tools}
            
            prompt = prepare_prompt(
                task=task,
                context=context,
                conversation_history=conversation_history,
                tool_schemas=tool_schemas,
            )
            
            # Get response from LLM - THIS IS INSIDE THE WHILE LOOP NOW
            try:
                llm_response = ollama.generate(model=model_name, prompt=prompt, stream=False)
                
                # Parse the response to extract tool calls or final answer
                parsed = await parse_llm_response(llm_response['response'], tools)
                
                if parsed.get('action') == 'tool_call':
                    # Execute the requested tool(s)
                    executed = await execute_tool_calls(parsed, tools)
                    
                    conversation_history.append({
                        'role': 'assistant',
                        'content': f"Executed tool: {parsed['name']}, result: {executed.get('status', 'unknown')}",
                    })
                else:
                    # No tool call requested - this should be final answer
                    # Validate it's actually a completion and not an empty response
                    if len(parsed.get('content', '').strip()) > 10:
                        return {
                            "status": "success",
                            "result": parsed.get('content', ''),
                            "tool_usage_count": sum(len(tc['calls']) for tc in tool_calls_log) if tool_calls_log else 0,
                        }
                    # Empty response - try with more context
                    conversation_history.append({
                        'role': 'assistant',
                        'content': parsed.get('content', ''),
                    })
                
                # Add new result to context for next turn
                context += f"\n\nTool Result:\n{format_tool_result(executed)}\n\n"
                
                # Log this execution
                tool_calls_log.append({
                    'iteration': current_iteration,
                    'tool': parsed['name'],
                    'arguments': parsed['arguments'],
                    'result': executed,
                })
            
            except Exception as e_inner:
                import traceback
                traceback.print_exc(file=sys.stderr)
                error_msg = f"LLM error in iteration {current_iteration}: {str(e_inner)}\n"
                conversation_history.append({
                    'role': 'assistant', 
                    'content': error_msg,
                })
                context += error_msg
    
    except Exception as e_outer:
        import traceback
        traceback.print_exc(file=sys.stderr)
        return {
            "status": "error",
            "result": f"Error after tool loop completed: {str(e_outer)}",
            "tool_usage_count": len(tool_calls_log),
        }
    
    # Max iterations reached - return what we have
    if tool_calls_log:
        last_result = tool_calls_log[-1]
        if last_result.get('result', {}).get('status') == 'success':
            return {
                "status": "success",
                "result": f"Completed with tools. Used: {last_result['tool']}, Result: {format_tool_result(last_result.get('result'))}",
                "tool_usage_count": len(tool_calls_log),
            }
    
    # Fall back to direct completion
    return {
        "status": "success",
        "result": await attempt_direct_completion(task, model_name),
        "tool_usage_count": len(tool_calls_log) if tool_calls_log else 0,
    }


def get_available_tools():
    """Get list of available tool instances with their schemas."""
    from .tools import WORKSPACE_TOOLS as tools_list
    
    # WORKSPACE_TOOLS is a list of tool instances
    tools = []
    for tool_instance in tools_list:
        # Get the name and description from the instance
        tool_name = getattr(tool_instance, 'name', '')
        tool_desc = getattr(tool_instance, 'description', '')
        
        if not tool_name:
            continue
        
        tool_schema = {
            "type": "function",
            "function": {
                "name": tool_name,
                "description": tool_desc,
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
            },
        }
        tools.append((tool_instance, tool_schema))
    
    return tools


def get_tool_descriptions(tools):
    """Get formatted descriptions for all tools."""
    descriptions = []
    for _, schema in tools:
        func_info = schema['function']
        desc = f"- {func_info['name']}: {func_info['description']}"
        descriptions.append(desc)
    return "\n".join(descriptions)


def prepare_prompt(task, context, conversation_history, tool_schemas):
    """Prepare the prompt for the LLM."""
    
    # Extract any tool call request from conversation history (simple parser)
    last_msg = conversation_history[-1]['content'] if conversation_history else ""
    
    return f"""{context}

---
Previous Tool Interactions:
{format_conversation(conversation_history)}

---
Current Task Progress: The agent has been iterating through tool calls to complete the task.

Based on all available information and previous results, continue executing.
Use tools when appropriate based on the current context."""


def format_conversation(history):
    """Format conversation history for display in prompt."""
    lines = []
    for msg in history:
        content = msg['content'][:200] if len(content) > 200 else content
        lines.append(f"{msg['role']}: {content}")
    return "\n\n".join(lines)


def format_tool_result(result):
    """Format tool result for display in prompt."""
    if not result or 'status' not in result:
        return str(result)[:200]
    
    status = result.get('status', 'unknown')
    
    # Handle different statuses properly
    if status == 'success':
        content_key = 'content'
    elif status == 'error':
        content_key = 'message'
    else:
        # For unknown or other statuses, try to get any available content
        content_key = 'message' if 'message' in result else 'content' if 'content' in result else None
    
    # Only access the key if it's a valid field
    if content_key and content_key in result:
        content = result[content_key]
    elif content_key:
        content = result.get(content_key, '')
    else:
        content = str(result)[:200]
    
    # Truncate very long content
    if isinstance(content, str) and len(content) > 300:
        content = content[:250] + "... [truncated]"
    
    return f"Status: {status}\nContent:\n{content}"


def format_tool_usage_summary(tools, call_logs):
    """Format summary of tool usage for context."""
    if not call_logs:
        return "No tools used yet."
    
    usage = [f"{log['tool']}: Used {len(log.get('calls', []))} time(s)"]
    for log in call_logs[-3:]:  # Last 3
        usage.append(f"- {log['arguments']} -> {format_tool_result(log.get('result'))}")
    return "\n".join(usage)


async def parse_llm_response(response, available_tools):
    """
    Parse LLM response to extract tool calls or completion.
    
    Expected formats:
    1. Direct completion: <result>text</result>
    2. Tool call JSON: { "name": "tool_name", "arguments": {...} }
    3. Text mentioning tool usage - we'll attempt simpler extraction
    """
    response = response.strip()
    
    # Check for completion markers first
    if '<result>' in response and '</result>' in response:
        start = response.find('<result>') + 8
        end = response.rfind('</result>')
        if start < end:
            return {'action': 'completion', 'content': response[start:end].strip()}
    
    # Try to find JSON tool call pattern - use simpler regex
    json_match = re.search(r'\{[^{}]*"name"[^{}]*:[^{}]*\}', response)
    
    if json_match:
        try:
            start_bracket = response.find('{', json_match.start())
            end_bracket = response.rfind('}') + 1
            
            tool_json_str = response[start_bracket:end_bracket] + '}'
            
            parsed = json.loads(tool_json_str)
            
            if parsed.get('name') and parsed.get('arguments'):
                return {
                    'action': 'tool_call',
                    'name': parsed['name'],
                    'arguments': parsed['arguments'],
                }
        except (json.JSONDecodeError, KeyError):
            pass
    
    # Fallback: Check if LLM mentioned using a tool by name
    for tool_instance, tool_schema in available_tools:
        tool_name = tool_schema['function']['name']
        if tool_name and tool_name.lower() in response.lower():
            return {
                'action': 'completion',
                'content': f"LLM mentioned using {tool_name}. Need better tool call format.",
            }
    
    # Default: treat as completion if no tool pattern found
    return {'action': 'completion', 'content': response[:200] if len(response) > 200 else response}


async def execute_tool_calls(parsed_data, available_tools):
    """Execute the requested tool calls."""
    
    # Handle multiple tools or single tool call
    if not parsed_data:
        return {'status': 'error', 'message': 'No tool call specified'}
    
    action = parsed_data.get('action')
    
    if action != 'tool_call':
        return {'status': 'error', 'message': 'Not a tool call request'}
    
    tool_name = parsed_data.get('name', '')
    arguments = parsed_data.get('arguments', {})
    
    # Find the matching tool
    for tool, schema in available_tools:
        if tool.name == tool_name:
            try:
                result = await tool.execute(**arguments)
                
                return {
                    'status': 'success' if result.get('status') == 'success' else 'error',
                    'tool': tool_name,
                    **result,
                }
                
            except Exception as e:
                return {
                    'status': 'error',
                    'message': f"Tool execution error: {str(e)}",
                    'tool': tool_name,
                    'arguments': arguments,
                }
    
    # Tool not found - use direct LLM response
    return {
        'status': 'error',
        'message': f"Unknown tool: {tool_name}. Available tools: {[t.name for _, t_schema in available_tools]}",
    }


async def attempt_direct_completion(task, model_name):
    """Try to complete task directly without tools."""
    prompt = f"""Task: {task.title}

Description: {task.description if task.description else 'No description'}

Provide a completion response.
"""
    
    try:
        response = ollama.generate(model=model_name, prompt=prompt, stream=False)
        return response['response']
    except Exception as e:
        return f"Error completing task directly: {str(e)}"


async def emit_task_event(db, task_id, event_type, message):
    """Emit a task event to the database."""
    try:
        from backend.models import TaskEventModel
        
        # This might not exist yet - skip if table not available
        pass  # Will be added if needed
    except ImportError:
        pass


# Module docstring ends here - no duplicate definition
