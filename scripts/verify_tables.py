import os
from sqlalchemy import create_engine, inspect
from backend.models import Base

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./relay.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

def verify_schema():
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    
    required_tables = [
        "projects",
        "tasks",
        "agents",
        "agent_tasks",
        "providers",
        "provider_configs",
        "checkpoints",
        "agent_runs",
        "execution_logs",
        "task_events"
    ]
    
    print(f"Found tables: {tables}")
    
    missing_tables = [t for t in required_tables if t not in tables]
    if missing_tables:
        print(f"Missing tables: {missing_tables}")
        return False
    
    print("All required core tables exist.")
    
    # Check for unapproved fields in providers
    columns = [c['name'] for c in inspector.get_columns("providers")]
    unapproved = ["quota_used", "quota_limit", "cooldown_until", "circuit_breaker_state"]
    
    for field in unapproved:
        if field in columns:
            print(f"Warning: Unapproved field '{field}' still exists in 'providers' table.")
            return False
            
    print("No unapproved fields found in 'providers'.")
    return True

if __name__ == "__main__":
    if verify_schema():
        print("Schema verification successful.")
    else:
        print("Schema verification failed.")
        exit(1)
