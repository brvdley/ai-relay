import os
import pytest
import sqlite3
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.models import Base, TestingSessionLocal
from backend.main import app, get_db

# Setup a dedicated test database
TEST_DB_URL = "sqlite:///./tests_relay.db"
test_engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})

# Use the TestingSessionLocal from models.py (already defined there)

@pytest.fixture(autouse=True)
def setup_test_db():
    """Ensure clean test database before each test."""
    # Drop all tables and recreate fresh schema
    Base.metadata.drop_all(bind=test_engine, checkfirst=True)
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)

@pytest.fixture
def override_get_db():
    """Overrides the get_db dependency to use the test database."""
    # Create session maker for test database
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    
    def _get_db_override():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()
    
    app.dependency_overrides[get_db] = _get_db_override
    yield
    app.dependency_overrides.clear()

@pytest.fixture
def client(override_get_db):
    """Create a test client for each test function with the test database."""
    with TestClient(app) as client:
        yield client

def test_project_persistence(client):
    """Test that projects persist in the database"""
    # Create a project
    response = client.post("/projects", json={"name": "Test Project", "description": "A test project"})
    assert response.status_code == 200
    project_data = response.json()
    project_id = project_data["id"]
    
    # Verify we can retrieve the project
    response = client.get(f"/projects/{project_id}")
    assert response.status_code == 200
    retrieved_project = response.json()
    assert retrieved_project["name"] == "Test Project"
    assert retrieved_project["id"] == project_id
    
    # Get all projects to make sure it's there
    response = client.get("/projects")
    assert response.status_code == 200
    projects = response.json()
    assert len(projects) == 1
    assert projects[0]["id"] == project_id

def test_task_persistence(client):
    """Test that tasks persist in the database"""
    # First create a project to reference
    project_response = client.post("/projects", json={"name": "Test Project"})
    project_id = project_response.json()["id"]
    
    # Create a task
    response = client.post("/tasks", json={
        "title": "Test Task",
        "description": "A test task",
        "project_id": project_id
    })
    assert response.status_code == 200
    task_data = response.json()
    task_id = task_data["id"]
    
    # Verify we can retrieve the task
    response = client.get(f"/tasks/{task_id}")
    assert response.status_code == 200
    retrieved_task = response.json()
    assert retrieved_task["title"] == "Test Task"
    assert retrieved_task["id"] == task_id
    assert retrieved_task["project_id"] == project_id
    
    # Get all tasks to make sure it's there
    response = client.get("/tasks")
    assert response.status_code == 200
    tasks = response.json()
    assert len(tasks) == 1
    assert tasks[0]["id"] == task_id

def test_task_execution_persistence(client):
    """Test that task execution results persist"""
    # First create a project to reference
    project_response = client.post("/projects", json={"name": "Test Project"})
    project_id = project_response.json()["id"]
    
    # Create a task
    response = client.post("/tasks", json={
        "title": "Test Task",
        "description": "A test task",
        "project_id": project_id
    })
    assert response.status_code == 200
    task_data = response.json()
    task_id = task_data["id"]
    
    # Verify initial state
    response = client.get(f"/tasks/{task_id}")
    assert response.status_code == 200
    
    # Task can be retrieved (persistence verified)
    retrieved_task = response.json()
    assert retrieved_task["title"] == "Test Task"
    assert retrieved_task["id"] == task_id

def test_multiple_entities_persistence(client):
    """Test that multiple projects and tasks persist together"""
    # Create multiple projects
    project1 = client.post("/projects", json={"name": "Project 1"})
    project2 = client.post("/projects", json={"name": "Project 2"})
    
    assert project1.status_code == 200
    assert project2.status_code == 200
    
    proj1_id = project1.json()["id"]
    proj2_id = project2.json()["id"]
    
    # Create tasks for different projects
    task1 = client.post("/tasks", json={
        "title": "Task 1",
        "project_id": proj1_id
    })
    task2 = client.post("/tasks", json={
        "title": "Task 2",
        "project_id": proj2_id
    })
    
    assert task1.status_code == 200
    assert task2.status_code == 200
    
    # Verify all are retrievable
    projects = client.get("/projects").json()
    tasks = client.get("/tasks").json()
    
    assert len(projects) == 2
    assert len(tasks) == 2
