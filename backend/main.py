from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Optional
import uvicorn
import uuid
import ollama
import json
import os
from datetime import datetime
from sqlalchemy.orm import Session
from backend.models import (
    ProjectModel, TaskModel, get_db
)
from backend.agent_executor import execute_task_with_agent

# Get Ollama model name from environment variable with fallback to default
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:9b-48k")

# --- API Models ---

class ProjectBase(BaseModel):
    name: str
    description: Optional[str] = None

class Project(ProjectBase):
    id: str
    created_at: datetime

    model_config = {
        "from_attributes": True
    }

class TaskBase(BaseModel):
    title: str
    description: Optional[str] = None
    project_id: str

class Task(TaskBase):
    id: str
    status: str = "pending"
    result: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime]

    model_config = {
        "from_attributes": True
    }

# --- API Endpoints ---

app = FastAPI(title="Relay Backend", version="0.1.0")

@app.get("/")
async def root():
    return {"message": "Relay Backend API"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

# Project endpoints
@app.post("/projects")
async def create_project(project: ProjectBase, db: Session = Depends(get_db)):
    project_id = str(uuid.uuid4())
    db_project = ProjectModel(id=project_id, **project.model_dump())
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    return db_project

@app.get("/projects")
async def get_projects(db: Session = Depends(get_db)):
    return db.query(ProjectModel).all()

@app.get("/projects/{project_id}")
async def get_project(project_id: str, db: Session = Depends(get_db)):
    db_project = db.query(ProjectModel).filter(ProjectModel.id == project_id).first()
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")
    return db_project

# Task endpoints
@app.post("/tasks")
async def create_task(task: TaskBase, db: Session = Depends(get_db)):
    task_id = str(uuid.uuid4())
    db_task = TaskModel(id=task_id, **task.model_dump())
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return db_task

@app.get("/tasks")
async def get_tasks(db: Session = Depends(get_db)):
    return db.query(TaskModel).all()

@app.get("/tasks/{task_id}")
async def get_task(task_id: str, db: Session = Depends(get_db)):
    db_task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
    return db_task

# Task execution endpoint - uses agent with iterative tool calling
@app.post("/tasks/{task_id}/execute")
async def execute_task(task_id: str, db: Session = Depends(get_db)):
    db_task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    try:
        # Use agent executor with iterative tool calling
        result = await execute_task_with_agent(task=db_task, db=db)
        
        return {
            "task_id": task_id,
            "status": result.get("status", "unknown"),
            "result": result.get("result", ""),
            "model_used": result.get("model_used", OLLAMA_MODEL),
        }
        
    except HTTPException:
        # Re-raise HTTP exceptions (404, 500)
        raise
    except Exception as e:
        db_task.status = "failed"
        db.commit()
        db.refresh(db_task)
        raise HTTPException(status_code=500, detail=f"Task execution failed: {str(e)}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
