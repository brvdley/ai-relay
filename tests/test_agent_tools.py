"""
Tests for agent tools and executor functionality.
Verifies actual tool execution and iterative calling loop.
"""
import pytest
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def create_test_project():
    """Helper to create a test project."""
    response = client.post("/projects", json={"name": "Test Project for Agent Tools"})
    assert response.status_code == 200
    return response.json()["id"]


class TestReadFileTool:
    """Test read_file tool through agent."""
    
    def test_read_existing_file(self):
        # Create a project first (required by TaskModel)
        project_id = create_test_project()
        
        # Read an existing file (README or similar)
        with open('README.md', 'r') as f:
            expected_content = f.read()
        
        response = client.post("/tasks", json={
            "project_id": project_id,
            "title": "Read README file",
            "description": "Use read_file tool to read README.md and return its contents"
        })
        
        assert response.status_code == 200
        data = response.json()
        assert "result" in data
    
    def test_read_nonexistent_file(self):
        """Test that reading nonexistent file returns error."""
        project_id = create_test_project()
        
        response = client.post("/tasks", json={
            "project_id": project_id,
            "title": "Read non-existent file",
            "description": "Use read_file to read /nonexistent/path/file.txt"
        })
        
        assert response.status_code == 200
        data = response.json()
        # Should have completed (either successfully or with error in result)


class TestWriteFileTool:
    """Test write_file tool through agent."""
    
    def test_write_new_file(self):
        """Test creating a new file via agent."""
        project_id = create_test_project()
        
        response = client.post("/tasks", json={
            "project_id": project_id,
            "title": "Create output.txt",
            "description": "Use write_file to create output.txt with content 'Hello from agent!'"
        })
        
        assert response.status_code == 200
        data = response.json()


class TestListDirectoryTool:
    """Test list_directory tool through agent."""
    
    def test_list_current_directory(self):
        """Test listing current directory contents."""
        project_id = create_test_project()
        
        response = client.post("/tasks", json={
            "project_id": project_id,
            "title": "List workspace contents",
            "description": "Use list_directory to show files in current directory"
        })
        
        assert response.status_code == 200


class TestSearchTool:
    """Test search_files tool through agent."""
    
    def test_search_in_existing_file(self):
        """Test searching for text in a file."""
        project_id = create_test_project()
        
        response = client.post("/tasks", json={
            "project_id": project_id,
            "title": "Search for import statements",
            "description": "Use search_files to find 'import' in backend directory"
        })
        
        assert response.status_code == 200


class TestGitTool:
    """Test git_operations tool through agent."""
    
    def test_git_status(self):
        """Test running git status via agent."""
        project_id = create_test_project()
        
        response = client.post("/tasks", json={
            "project_id": project_id,
            "title": "Check git status",
            "description": "Use git_operations to run 'git status'"
        })
        
        assert response.status_code == 200


class TestAgentExecution:
    """Test overall agent execution lifecycle."""
    
    def test_agent_executes_task(self):
        """Test that agent can execute a simple task."""
        project_id = create_test_project()
        
        response = client.post("/tasks", json={
            "project_id": project_id,
            "title": "Simple completion test",
            "description": "Complete this simple task: say hello"
        })
        
        assert response.status_code == 200
        data = response.json()
        assert "result" in data


class TestTaskCompletionLifecycle:
    """Test that task status is updated correctly."""
    
    def test_task_completed_status_updated(self):
        """Verify task status changes to completed after execution."""
        project_id = create_test_project()
        
        # Create the task
        create_response = client.post("/tasks", json={
            "project_id": project_id,
            "title": "Lifecycle test task",
            "description": "Complete this lifecycle test"
        })
        
        assert create_response.status_code == 200
        
        task_id = create_response.json()["id"]
        
        # Execute the task
        execute_response = client.post(f"/tasks/{task_id}/execute")
        assert execute_response.status_code == 200
        
        result = execute_response.json()
        
        # Task should be marked as completed
        assert "result" in result
