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

# Get Ollama model name from environment variable with fallback to default
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3-coder:16k")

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

# Task execution endpoint
@app.post("/tasks/{task_id}/execute")
async def execute_task(task_id: str, db: Session = Depends(get_db)):
    db_task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    try:
        model_name = OLLAMA_MODEL
        
        prompt = f"""
Task: {db_task.title}
Description: {db_task.description if db_task.description else 'No description provided'}
Execute this task and provide a detailed response.
        """
        
        response = ollama.generate(
            model=model_name,
            prompt=prompt,
            stream=False
        )
        
        db_task.result = response['response']
        db_task.status = "completed"
        db_task.completed_at = datetime.utcnow()
        
        db.commit()
        db.refresh(db_task)
        
        return {
            "task_id": task_id,
            "status": db_task.status,
            "result": db_task.result
        }
        
    except Exception as e:
        db_task.status = "failed"
        db.commit()
        db.refresh(db_task)
        raise HTTPException(status_code=500, detail=f"Task execution failed: {str(e)}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
