import os
import uuid
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, Boolean, ForeignKey, Integer, Float, JSON, UniqueConstraint
from sqlalchemy.types import LargeBinary


from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine

# Configuration
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./relay.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 30})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --- Database Models ---

class ProjectModel(Base):
    __tablename__ = "projects"
    
    id = Column(String, primary_key=True, index=True)
    name = Column(String, index=True, nullable=False)
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    status = Column(String, default="active")
    last_activity = Column(DateTime, default=datetime.utcnow)

class TaskModel(Base):
    __tablename__ = "tasks"
    
    id = Column(String, primary_key=True, index=True)
    project_id = Column(String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    title = Column(String, index=True, nullable=False)
    description = Column(Text)
    status = Column(String, default="pending")
    priority = Column(Integer, default=1)
    result = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
    model_used = Column(String)
    retry_count = Column(Integer, default=0)

class AgentModel(Base):
    __tablename__ = "agents"
    
    id = Column(String, primary_key=True, index=True)
    name = Column(String, index=True)
    type = Column(String) # planner, researcher, implementer, debugger
    project_id = Column(String, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String, default="active")

class AgentTaskModel(Base):
    __tablename__ = "agent_tasks"
    
    id = Column(String, primary_key=True, index=True)
    agent_id = Column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    task_id = Column(String, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    assigned_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)
    result = Column(Text)

class ProviderModel(Base):
    __tablename__ = "providers"
    
    id = Column(String, primary_key=True, index=True)
    name = Column(String, index=True)
    type = Column(String) # local, cloud
    status = Column(String, default="active")
    capabilities = Column(JSON)
    configured = Column(Boolean, default=False)
    last_heartbeat = Column(DateTime)
    quota_used = Column(Integer, default=0)
    quota_limit = Column(Integer, default=0)
    last_successful_request = Column(DateTime)
    last_failure = Column(DateTime)
    cooldown_until = Column(DateTime)
    circuit_breaker_state = Column(String, default="closed")

class ProviderConfigModel(Base):
    __tablename__ = "provider_configs"
    
    id = Column(String, primary_key=True, index=True)
    provider_id = Column(String, ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    config_key = Column(String, nullable=False)
    config_value = Column(Text)
    
    __table_args__ = (
        UniqueConstraint("provider_id", "config_key", name="uq_provider_config"),
    )

class CheckpointModel(Base):
    __tablename__ = "checkpoints"
    
    id = Column(String, primary_key=True, index=True)
    task_id = Column(String, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    type = Column(String) # agent_state, model_state
    data = Column(LargeBinary)
    git_commit_hash = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    description = Column(Text)

class AgentRunModel(Base):
    __tablename__ = "agent_runs"
    
    id = Column(String, primary_key=True, index=True)
    task_id = Column(String, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    agent_id = Column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    provider_id = Column(String, ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    model_name = Column(String)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)
    status = Column(String, default="pending")
    error_message = Column(Text)
    output = Column(Text)
    retry_count = Column(Integer, default=0)

class ExecutionLogModel(Base):
    __tablename__ = "execution_logs"
    
    id = Column(String, primary_key=True, index=True)
    agent_run_id = Column(String, ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False)
    action = Column(String)
    tool_name = Column(String)
    input_data = Column(Text)
    output_data = Column(Text)
    timestamp = Column(DateTime, default=datetime.utcnow)
    duration_seconds = Column(Float)

class SchemaMigrationModel(Base):
    __tablename__ = "schema_migrations"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    applied_at = Column(DateTime, default=datetime.utcnow)

# --- Dependency ---

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- Create Tables ---

# Note: This script is for the initial setup or migrations.
# Base.metadata.create_all(bind=engine)
