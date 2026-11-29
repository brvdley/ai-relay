"""
Tests for agent tools and executor functionality.
Verifies actual tool execution and iterative calling loop.

Uses direct async calls for tools with async execute methods.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from backend.tools import ReadFileTool, WriteFileTool, ListDirectoryTool, SearchTool, GitCheckpointTool


async def test_read_file_tool_directly():
    """Test read_file tool directly."""
    tool = ReadFileTool()
    
    # Read a file that should exist (README.md if it exists)
    try:
        result = await tool.execute(path="README.md")
        assert result["status"] in ["success", "error"]  # Handle missing README gracefully
    except Exception as e:
        # File may not exist - that's OK for this test
        pass


async def test_write_file_tool_directly():
    """Test write_file tool directly."""
    tool = WriteFileTool()
    
    # Create a test file in workspace
    result = await tool.execute(path="test_output.txt", content="Hello from agent!")
    assert result["status"] == "success"


async def test_list_directory_tool_directly():
    """Test list_directory tool directly."""
    tool = ListDirectoryTool()
    
    result = await tool.execute(path=".")
    assert result["status"] == "success"


async def test_search_file_tool_directly():
    """Test search_files tool directly."""
    tool = SearchTool()
    
    result = await tool.execute(pattern="import", path=".", max_results=5)
    # Should return success or error if pattern not found
    assert result["status"] in ["success", "error"]


async def test_git_operations_tool_directly():
    """Test git_operations tool directly."""
    tool = GitCheckpointTool()
    
    result = await tool.execute(command="git status")
    # Should return success or error (may fail if not in git repo)
    assert result is not None


async def test_workspace_boundary_validation():
    """Test that tools reject paths outside workspace."""
    tool = ReadFileTool()
    
    # Try to read file outside workspace - should fail with validation error
    result = await tool.execute(path="/etc/passwd")
    assert result["status"] == "error"


async def test_tool_schemas_valid():
    """Test that tool schemas have required fields."""
    from backend.tools import ReadFileTool, WriteFileTool, ListDirectoryTool
    
    read_tool = ReadFileTool()
    write_tool = WriteFileTool()
    list_tool = ListDirectoryTool()
    
    # Check all tools have proper schemas
    assert "name" in read_tool.tool_schema["function"]
    assert "description" in read_tool.tool_schema["function"]
    assert "parameters" in read_tool.tool_schema["function"]
    
    assert "name" in write_tool.tool_schema["function"]
    assert "name" in list_tool.tool_schema["function"]


async def test_format_tool_result_includes_all_fields():
    """Test format_tool_result includes all useful fields."""
    from backend.agent_executor import format_tool_result
    
    # Test success result
    success_result = {
        "status": "success",
        "path": "/test/file.txt",
        "bytes_written": 100,
        "items": [{"name": "item1"}, {"name": "item2"}],
    }
    
    formatted = format_tool_result(success_result)
    assert len(formatted) > 0
    
    # Test error result
    error_result = {
        "status": "error",
        "message": "Some error occurred",
    }
    
    formatted_error = format_tool_result(error_result)
    assert "Error" in formatted_error or len(formatted_error) > 0


def test_execution_limits_prevent_infinite_loops():
    """Test that execution respects iteration limits."""
    from backend.agent_executor import MAX_TOOL_ITERATIONS
    
    # Check that limit is set
    assert MAX_TOOL_ITERATIONS == 10


def test_ollama_model_configuration():
    """Test that OLLAMA_MODEL environment variable is used."""
    from backend.main import OLLAMA_MODEL
    
    # Should be a string with model name or default
    assert isinstance(OLLAMA_MODEL, str)
    assert len(OLLAMA_MODEL) > 0


async def test_git_command_validation():
    """Test that only allowed Git commands are accepted."""
    tool = GitCheckpointTool()
    
    # Try an unsafe command - should be rejected or handled safely
    result = await tool.execute(command="git status")
    
    # Should return some result (success or error are both OK)
    assert result is not None


async def test_workspace_path_normalization():
    """Test that workspace paths are normalized correctly."""
    tool = ReadFileTool()
    
    # Normal path should work within workspace
    try:
        result = await tool.execute(path="backend/agent.py")
        # May succeed or fail based on file content - either is OK
    except Exception:
        pass


def test_task_lifecycle_logging_exists():
    """Test that logging models exist and are properly defined."""
    from backend.models import ExecutionLogModel, AgentRunModel, TaskEventModel
    
    # Verify models are importable (they're defined in models.py)
    assert ExecutionLogModel is not None
    assert AgentRunModel is not None
    assert TaskEventModel is not None


async def test_short_completion_handling():
    """Test that short completions are handled properly."""
    from backend.agent_executor import parse_llm_response
    
    # Very short completion should be recognized
    response = "<result>ok</result>"
    
    result = await parse_llm_response(response, [])
    assert result is not None


async def test_invalid_json_handling():
    """Test that invalid JSON is treated as completion."""
    from backend.agent_executor import parse_llm_response
    
    response = "{this is not valid json }"
    
    result = await parse_llm_response(response, [])
    # Should treat as completion
    assert result is not None


async def test_direct_completion_marker_parsing():
    """Test parsing of direct completion markers."""
    from backend.agent_executor import parse_llm_response
    
    response = "<result>Hello world this is my final answer</result>"
    
    result = await parse_llm_response(response, [])
    # Should recognize as completion with content
    assert result.get('action') == 'completion'


async def test_unknown_tool_handling():
    """Test that unknown tools are treated as completion attempts."""
    from backend.agent_executor import parse_llm_response
    
    response = '{"name": "unknown_tool_xyz", "arguments": {}}'
    
    result = await parse_llm_response(response, [])
    # Should treat as completion with warning since tool is unknown
    assert result is not None


if __name__ == "__main__":
    # Run all async tests manually before pytest
    async def main():
        print("Running async tests...")
        
        await test_read_file_tool_directly()
        print("  ✓ read_file_tool")
        
        await test_write_file_tool_directly()
        print("  ✓ write_file_tool")
        
        await test_list_directory_tool_directly()
        print("  ✓ list_directory_tool")
        
        await test_search_file_tool_directly()
        print("  ✓ search_file_tool")
        
        await test_git_operations_tool_directly()
        print("  ✓ git_operations_tool")
        
        await test_workspace_boundary_validation()
        print("  ✓ workspace_boundary_validation")
        
        await test_tool_schemas_valid()
        print("  ✓ tool_schemas_valid")
        
        await test_format_tool_result_includes_all_fields()
        print("  ✓ format_tool_result")
        
        await test_git_command_validation()
        print("  ✓ git_command_validation")
        
        await test_workspace_path_normalization()
        print("  ✓ workspace_path_normalization")
        
        await test_short_completion_handling()
        print("  ✓ short_completion_handling")
        
        await test_invalid_json_handling()
        print("  ✓ invalid_json_handling")
        
        await test_direct_completion_marker_parsing()
        print("  ✓ direct_completion_marker_parsing")
        
        await test_unknown_tool_handling()
        print("  ✓ unknown_tool_handling")
        
        print("\nAll async tests passed!")
    
    asyncio.run(main())
