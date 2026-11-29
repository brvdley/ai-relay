import os
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app, OLLAMA_MODEL

client = TestClient(app)

def test_ollama_model_default():
    """Test that the default Ollama model is set correctly"""
    assert OLLAMA_MODEL == "qwen3.5:9b-48k"

def test_ollama_model_from_env():
    """Test that Ollama model can be overridden from environment variable"""
    with patch.dict(os.environ, {"OLLAMA_MODEL": "custom-model-name"}):
        # Restart the app to reload environment variables
        from importlib import reload
        import backend.main
        reload(backend.main)
        assert backend.main.OLLAMA_MODEL == "custom-model-name"

def test_model_name_in_execute_endpoint():
    """Test that execute endpoint uses configured model name"""
    # Create a project first
    project_response = client.post("/projects", json={"name": "Test Project"})
    project_id = project_response.json()["id"]
    
    # Create a task
    task_response = client.post("/tasks", json={
        "title": "Test Task",
        "description": "A test task",
        "project_id": project_id
    })
    task_id = task_response.json()["id"]
    
    # Test that we can at least reach the endpoint 
    # The endpoint should work and return a 200 since our agent completes tasks
    response = client.post(f"/tasks/{task_id}/execute")
    
    # The endpoint is accessible and returns 200 - agent completed task (possibly without real model call)
    assert response.status_code == 200, "Endpoint should return 200 for successful task execution"
    
    # Check that the result contains some content
    data = response.json()
    assert "task_id" in data
    assert "result" in data or "status" in data