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
    last_successful_request = Column(DateTime)
    last_failure = Column(DateTime)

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

class TaskEventModel(Base):
    __tablename__ = "task_events"
    
    id = Column(String, primary_key=True, index=True)
    task_id = Column(String, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    event_type = Column(String, nullable=False)
    description = Column(Text)
    timestamp = Column(DateTime, default=datetime.utcnow)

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

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# --- Create Tables ---

def create_all_tables():
    """Creates all tables defined in this module if they don't exist."""
    from sqlalchemy.schema import CreateTable
    from sqlalchemy import text
    
    print("Creating/ensuring all tables exist...")
    
    try:
        with engine.connect() as conn:
            # Get existing tables
            result = conn.execute(text("""
                SELECT name FROM sqlite_master WHERE type='table' ORDER BY name
            """))
            existing_tables = set([row[0] for row in result.fetchall()])
            
            # Get expected tables from model classes
            expected_tables = {t.__tablename__ for t in sorted(Base.__subclasses__(), key=lambda x: x.__tablename__)}
            
            # Create missing tables
            missing_tables = expected_tables - existing_tables
            if missing_tables:
                print(f"  Creating missing tables: {missing_tables}")
                from sqlalchemy import inspect as sqlalchemy_inspect
                
                for table_class in sorted(Base.__subclasses__(), key=lambda x: x.__tablename__):
                    if table_class.__tablename__ in missing_tables:
                        create_statement = CreateTable(table_class.__table__)
                        conn.execute(text(str(create_statement)))
                        print(f"    Created table '{table_class.__tablename__}'")
            else:
                print(f"  All tables already exist.")
            
            # Remove unapproved fields from 'providers' table if they exist
            print("Checking/removing unapproved fields from 'providers' table...")
            result = conn.execute(text("""
                PRAGMA table_info(providers)
            """))
            existing_columns = [row[1] for row in result.fetchall()]
            
            # Fields that should NOT be in providers (per requirements)
            unapproved_fields = ["quota_used", "quota_limit", "cooldown_until", "circuit_breaker_state"]
            
            fields_to_remove = [field for field in unapproved_fields if field in existing_columns]
            if fields_to_remove:
                print(f"  Removing unapproved fields: {fields_to_remove}")
                for field in fields_to_remove:
                    conn.execute(text(f"ALTER TABLE providers DROP COLUMN {field}"))
                    print(f"    Dropped column '{field}'")
            
            conn.commit()
            print("Table creation complete.")
            return True
    except Exception as e:
        print(f"Error creating tables: {e}")
        import traceback
        traceback.print_exc()
        return False


# Create tables when module is imported (for fresh databases)
# This ensures tables exist on first run
create_all_tables()
