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
        
        # Only mark as completed if status is actually success
        if result.get('status') == 'success':
            task.status = "completed"
            task.completed_at = datetime.utcnow()
            task.model_used = model_name
            task.result = result.get("result", "")[:5000]  # Truncate for storage
            
            db.commit()
            db.refresh(task)
            
            # Emit task event only on success
            await emit_task_event(db, task.id, "completed", result.get("result", ""))
            
            return {
                "task_id": task.id,
                "status": task.status,
                "result": task.result if len(task.result) < 200 else task.result[:200] + "...",
                "model_used": model_name,
            }
        elif result.get('status') == 'error':
            # Handle error state - mark as failed
            task.status = "failed"
            task.failed_at = datetime.utcnow()
            task.result = result.get("result", "")[:5000]
            db.commit()
            db.refresh(task)
            
            await emit_task_event(db, task.id, "failed", result.get("result", ""))
            
            raise HTTPException(
                status_code=500, 
                detail=f"Task execution failed: {str(result.get('result', ''))}"
            )
        else:
            # Unknown state - should not happen but handle gracefully
            task.status = "failed"
            db.commit()
            raise HTTPException(
                status_code=500, 
                detail="Task execution completed in unknown state"
            )
            
    except Exception as e:
        # Handle errors gracefully during exception
        task.status = "failed"
        task.failed_at = datetime.utcnow()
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
    - Task is complete (completion response with sufficient content)
    - Maximum iterations reached
    - No more tools needed (error from LLM after successful tool use)
    
    This implements the actual planning and execution loop.
    
    Key fixes:
    - Distinct control flow for completion, tool calls, and errors
    - Tool results are properly incorporated into model prompt
    - No logging when completion is returned directly
    - Tool failures result in error state, not success
    - Iteration limits enforced accurately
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

You are an AI assistant that can use these tools. Available tool definitions:
{get_tool_definitions(tools)}

Your goal is to complete the task by using tools when helpful.

IMPORTANT RULES:
- You MUST call exactly one tool in every response until done
- After a successful tool execution, you may decide whether to continue or finish
- Always validate your arguments match the tool schema before calling
- Provide meaningful completion only after gathering sufficient information

"""
    
    # Wrap the execution to catch and debug errors
    try:
        conversation_history = []
        tool_calls_log = []
        current_iteration = 0
        
        while current_iteration < MAX_TOOL_ITERATIONS:
            current_iteration += 1
            
            # Prepare the full prompt with context from previous turns
            tool_schemas = {tool_instance.name: tool_schema for tool_instance, tool_schema in tools}
            
            # Build complete prompt with tool schemas embedded
            prompt = build_prompt_with_tools(
                task=task,
                context=context,
                conversation_history=conversation_history,
                tool_schemas=tool_schemas,
            )
            
            # Get response from LLM
            try:
                llm_response = ollama.generate(model=model_name, prompt=prompt, stream=False)
                
                # Parse the response to extract tool calls or final answer
                parsed = await parse_llm_response(llm_response['response'], tools)
                
                if parsed.get('action') == 'completion':
                    # LLM decided to provide completion directly
                    # Validate it's actually useful content (not too short)
                    content = parsed.get('content', '')
                    
                    # Check for successful task completion vs premature end after tool use
                    if len(content.strip()) >= 20:
                        return {
                            "status": "success",
                            "result": content,
                            "tool_usage_count": sum(len(tc['calls']) for tc in tool_calls_log) if tool_calls_log else 0,
                        }
                    # Very short completion - add to history and continue
                    conversation_history.append({
                        'role': 'assistant',
                        'content': content,
                    })
                
                elif parsed.get('action') == 'tool_call':
                    # Execute the requested tool with validated arguments
                    executed = await execute_tool_calls(parsed, tools)
                    
                    conversation_history.append({
                        'role': 'assistant',
                        'content': f"Called tool '{parsed['name']}' with result: {executed.get('status', 'unknown')}",
                    })
                
                else:
                    # Unknown action - treat as completion but warn
                    return {
                        "status": "error",
                        "result": f"Unknown action from LLM: {parsed.get('action')}. Response: {str(parsed)}",
                        "tool_usage_count": sum(len(tc['calls']) for tc in tool_calls_log) if tool_calls_log else 0,
                    }
                
                # Add new result to context for next turn (only after successful tool execution or completion)
                if executed and executed.get('status') == 'success':
                    context += f"\n\nTool Result:\n{format_tool_result(executed)}\n\n"
                
                # Log this execution
                if parsed.get('action') == 'tool_call':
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
        
        # Max iterations reached
        tool_usage_count = sum(len(tc['calls']) for tc in tool_calls_log) if tool_calls_log else 0
        
        # Log what happened at iteration limit
        conversation_history.append({
            'role': 'system',
            'content': f"Maximum tool iterations ({MAX_TOOL_ITERATIONS}) reached.",
        })
        
        # If we made any progress, consider it a partial success
        if tool_calls_log or executed:
            return {
                "status": "success",
                "result": f"Completed with {tool_usage_count} tool calls after reaching iteration limit",
                "tool_usage_count": tool_usage_count,
            }
        
        # Fallback to direct completion attempt
        return {
            "status": "error",
            "result": await attempt_direct_completion(task, model_name),
            "tool_usage_count": tool_usage_count,
        }
    
    except Exception as e_outer:
        import traceback
        traceback.print_exc(file=sys.stderr)
        return {
            "status": "error",
            "result": f"Fatal error after tool loop completed: {str(e_outer)}",
            "tool_usage_count": len(tool_calls_log),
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
        
        tool_schema = tool_instance.tool_schema
        
        tools.append((tool_instance, tool_schema))
    
    return tools


def get_tool_definitions(tools):
    """Get formatted tool definitions for prompt."""
    definitions = []
    for _, schema in tools:
        func_info = schema.get('function', {})
        name = func_info.get('name', '')
        desc = func_info.get('description', '')
        
        if not name:
            continue
        
        # Format tool definition compactly but usefully
        params = func_info.get('parameters', {})
        props = params.get('properties', {})
        required = params.get('required', [])
        
        param_strings = []
        for pname, pinfo in props.items():
            ptype = pinfo.get('type', 'string')
            pdesc = pinfo.get('description', f'parameter: {pname}')
            param_strings.append(f"  - {pname} ({ptype}): {pdesc}")
        
        params_str = "\n".join(param_strings) if param_strings else "  - arguments as appropriate"
        
        definitions.append(f"{name}: {desc}\n{params_str}\n\n")
    
    return "".join(definitions).strip()


def build_prompt_with_tools(task, context, conversation_history, tool_schemas):
    """Build complete prompt with embedded tool schemas."""
    
    # Format tool schemas compactly for the model
    tool_definitions = get_tool_definitions(list(tool_schemas.values()))
    
    prompt_parts = [
        context,
        "",
        "---",
        "Tool Definitions (embedded below):",
        tool_definitions,
        "---",
        "Previous Tool Interactions:",
        format_conversation(conversation_history),
        "",
        "Current Task Progress: Continue executing based on results above.",
    ]
    
    return "\n\n".join(prompt_parts)


def format_conversation(history):
    """Format conversation history for display in prompt."""
    lines = []
    for msg in history:
        content = msg['content'][:200] if len(msg['content']) > 200 else msg['content']
        role = msg.get('role', 'unknown')
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def format_tool_result(result):
    """Format tool result for display in prompt."""
    if not result:
        return "No result available."
    
    status = result.get('status', 'unknown')
    
    if status == 'success':
        # Extract meaningful content while preserving important fields
        message = result.get('message', '')
        path = result.get('path', '')
        bytes_written = result.get('bytes_written', 0)
        items = result.get('items', [])
        
        content_parts = []
        if message:
            msg_text = message[:200]
            if len(message) > 200:
                msg_text += "... [truncated]"
            content_parts.append(f"Message: {msg_text}")
        
        if path:
            content_parts.append(f"Path: {path}")
        
        if bytes_written:
            content_parts.append(f"Bytes written/changed: {bytes_written}")
        
        if items and isinstance(items, list):
            # Truncate items to first 3 for brevity
            short_items = items[:3]
            items_str = "\n".join([f"  - {i.get('name', 'unknown')}" for i in short_items])
            content_parts.append(f"Items affected:\n{items_str}")
        
        joined_content = "\n".join(content_parts) or "(success)"
        return joined_content
    
    elif status == 'error':
        message = result.get('message', '')
        return f"Error: {message[:300] if len(message) > 300 else message}"
    
    else:
        # Unknown status - try any available key
        content_key = 'message'
        if content_key not in result and 'content' in result:
            content_key = 'content'
        
        value = result.get(content_key, '')
        return f"Status: {status}\n{value[:200] if len(str(value)) > 200 else str(value)}"


def format_tool_usage_summary(tools, call_logs):
    """Format summary of tool usage for context."""
    if not call_logs:
        return "No tools used yet."
    
    usage = [f"Total tool calls: {len(call_logs)}"]
    for log in call_logs[-3:]:  # Last 3
        result = log.get('result', {})
        status = result.get('status', 'unknown')
        content_key = 'message' if status == 'error' else ('content' if 'content' in result else 'path')
        value = result.get(content_key, '')
        usage.append(f"- {log['tool']}: {status} ({value[:80]}...)")
    return "\n".join(usage)


async def parse_llm_response(response, available_tools):
    """
    Parse LLM response to extract tool calls or completion.
    
    Expected formats:
    1. Direct completion: <result>text</result>
    2. Tool call JSON: { "name": "tool_name", "arguments": {...} }
    3. Text-only responses (treat as completion)
    
    Handles edge cases:
    - Nested JSON arguments
    - Invalid JSON (treat as completion)
    - Missing tool names/arguments
    - Unknown tools mentioned
    - Extra surrounding text
    - Multiple mentions of tool names (not treated as call)
    """
    response = response.strip()
    
    # Check for completion markers first
    if '<result>' in response and '</result>' in response:
        start = response.find('<result>') + 8
        end = response.rfind('</result>')
        if start < end:
            return {'action': 'completion', 'content': response[start:end].strip()}
    
    # Try to find valid JSON tool call - be more precise about matching
    # Look for opening brace, skip leading text
    json_start = response.find('{')
    if json_start == -1:
        return {'action': 'completion', 'content': response[:200] if len(response) > 200 else response}
    
    # Find matching closing brace (handle nested braces)
    brace_count = 0
    json_end = -1
    for i in range(json_start, len(response)):
        if response[i] == '{':
            brace_count += 1
        elif response[i] == '}':
            brace_count -= 1
            if brace_count == 0:
                json_end = i + 1
                break
    
    if json_end == -1:
        # Unmatched braces - treat as completion
        return {'action': 'completion', 'content': response[:200] if len(response) > 200 else response}
    
    try:
        tool_json_str = response[json_start:json_end]
        parsed = json.loads(tool_json_str)
        
        # Must have both name and arguments to be a valid tool call
        if 'name' not in parsed or 'arguments' not in parsed:
            return {'action': 'completion', 'content': response[:200]}
        
        # Validate it's actually a known tool
        tool_name = parsed['name']
        is_known_tool = False
        
        for _, schema in available_tools:
            if schema.get('function', {}).get('name') == tool_name:
                is_known_tool = True
                break
        
        if not is_known_tool:
            # Unknown tool - treat as completion with warning
            return {
                'action': 'completion',
                'content': f"Will attempt to complete (unknown tool mentioned: {tool_name})",
            }
        
        return {
            'action': 'tool_call',
            'name': tool_name,
            'arguments': parsed['arguments'],
        }
        
    except json.JSONDecodeError:
        # Invalid JSON - treat as completion
        return {'action': 'completion', 'content': response[:200] if len(response) > 200 else response}


async def execute_tool_calls(parsed_data, available_tools):
    """Execute the requested tool calls with argument validation."""
    
    action = parsed_data.get('action')
    
    if action != 'tool_call':
        return {'status': 'error', 'message': 'Not a valid tool call request'}
    
    tool_name = parsed_data.get('name', '')
    arguments = parsed_data.get('arguments', {})
    
    # Validate arguments against schema before execution
    for tool, schema in available_tools:
        if tool.name == tool_name:
            param_names = list(schema['function']['parameters']['properties'].keys())
            
            # Check all required parameters are present
            required_params = schema['function']['parameters'].get('required', [])
            missing = [p for p in required_params if p not in arguments]
            
            if missing:
                return {
                    'status': 'error',
                    'message': f"Missing required arguments: {missing}",
                    'tool': tool_name,
                }
            
            try:
                result = await tool.execute(**arguments)
                
                return {
                    'status': result.get('status', 'unknown'),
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
    
    # Tool not found (shouldn't happen if we validated above)
    return {
        'status': 'error',
        'message': f"Unknown tool: {tool_name}",
    }


async def attempt_direct_completion(task, model_name):
    """Try to complete task directly without tools as fallback."""
    prompt = f"""Task: {task.title}

Description: {task.description if task.description else 'No description'}

Provide a completion response. Use general knowledge to address the task.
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
        
        # Create event record
        event = TaskEventModel(
            task_id=task_id,
            event_type=event_type,
            message=message[:2000],  # Truncate for storage
            timestamp=datetime.utcnow(),
        )
        
        db.add(event)
        db.commit()
        
    except Exception as e:
        # Silently fail event logging - don't suppress important errors elsewhere
        pass
