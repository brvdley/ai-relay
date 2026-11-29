import os
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from backend.main import app, OLLAMA_MODEL

client = TestClient(app)


def test_ollama_model_default():
    """Test that the default Ollama model is set correctly"""
    assert OLLAMA_MODEL == "qwen3.5:9b-48k"


@patch.dict(os.environ, {"OLLAMA_MODEL": "custom-model-name"})
def test_ollama_model_from_env():
    """Test that Ollama model can be overridden from environment variable"""
    # Need to reload the module to pick up new env var
    from importlib import reload
    import backend.main
    reload(backend.main)
    assert backend.main.OLLAMA_MODEL == "custom-model-name"


@patch('backend.agent_executor.ollama')
def test_model_name_in_execute_endpoint(mock_ollama):
    """Test that execute endpoint uses configured model name"""
    
    # Reload backend.main to ensure we pick up current environment value (after any env var changes from previous tests)
    from importlib import reload
    import backend.main
    reload(backend.main)
    current_model = backend.main.OLLAMA_MODEL
    
    # Setup mock response - agent should complete task without real Ollama call
    mock_ollama.generate.return_value = {
        'response': '''I have completed the task. Here is my final answer:

This is a test completion message for the task. The agent has used various tools to explore the workspace, read files, and gather information. Now I'm ready to provide a final conclusion based on everything I've discovered during this investigation.
''',
        'model': current_model,
    }
    
    # Create a project first
    project_response = client.post("/projects", json={"name": "Test Project"})
    project_id = project_response.json()["id"]
    
    # Create a task
    task_response = client.post("/tasks", json={
        "title": "Test Task with Ollama",
        "description": "A test task that uses the AI agent",
        "project_id": project_id
    })
    task_id = task_response.json()["id"]
    
    # Test that we can execute the task with mocked Ollama
    response = client.post(f"/tasks/{task_id}/execute")
    
    # The endpoint is accessible and returns 200 - agent completed task (with mock)
    assert response.status_code == 200, f"Endpoint returned {response.status_code}, body: {response.text}"
    
    # Check that the result contains some content
    data = response.json()
    assert "task_id" in data
    assert "result" in data or "status" in data
    
    # Verify that ollama.generate was called with the right model (using current_model from reloaded module)
    mock_ollama.generate.assert_called()
    call_kwargs = mock_ollama.generate.call_args
    assert call_kwargs[1]['model'] == current_model, f"Expected model {current_model}, got {call_kwargs[1]['model']}"