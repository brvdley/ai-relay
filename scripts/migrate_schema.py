import os
import sys
import sqlite3
import time
from datetime import datetime
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from backend.models import ProjectModel, TaskModel, get_db, engine, SessionLocal

def migrate_schema(db_path="relay.db"):
    """
    Migrates the relay.db database from the old schema to the new schema.
    """
    engine = create_engine(f"sqlite:///{db_path}")
    Session = sessionmaker(bind=engine)
    session = Session()

    print(f"Starting migration on {db_path}...")

    try:
        # 1. Add new columns to 'projects'
        print("Adding new columns to 'projects' table...")
        columns_to_add = [
            ("updated_at", "DATETIME"),
            ("status", "TEXT DEFAULT 'active'"),
            ("last_activity", "DATETIME")
        ]
        
        for col_name, col_def in columns_to_add:
            # Check if column exists
            cursor = session.execute(text(f"PRAGMA table_info(projects)"))
            existing_cols = [row[1] for row in cursor.fetchall()]
            if col_name not in existing_cols:
                print(f"Adding {col_name} column...")
                session.execute(text(f"ALTER TABLE projects ADD COLUMN {col_name} {col_def}"))
            else:
                print(f"Column {col_name} already exists, skipping.")

        # Update default values for new columns in existing records
        now = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        session.execute(text(f"UPDATE projects SET updated_at = '{now}', last_activity = '{now}'"))

        # 2. Add new columns to 'tasks'
        print("Adding new columns to 'tasks' table...")
        columns_to_add = [
            ("priority", "INTEGER DEFAULT 1"),
            ("started_at", "DATETIME"),
            ("model_used", "TEXT"),
            ("retry_count", "INTEGER DEFAULT 0"),
            ("result", "TEXT")
        ]
        
        for col_name, col_def in columns_to_add:
            # Check if column exists
            cursor = session.execute(text(f"PRAGMA table_info(tasks)"))
            existing_cols = [row[1] for row in cursor.fetchall()]
            if col_name not in existing_cols:
                print(f"Adding {col_name} column...")
                session.execute(text(f"ALTER TABLE tasks ADD COLUMN {col_name} {col_def}"))
            else:
                print(f"Column {col_name} already exists, skipping.")


        session.commit()
        print("Migration successful!")
    except Exception as e:
        session.rollback()
        print(f"Migration failed: {e}")
        sys.exit(1)
    finally:
        session.close()

def run_test_migration():
    """
    Runs the migration on a temporary database for testing.
    """
    test_db = "test_relay.db"
    if os.path.exists(test_db):
        os.remove(test_db)
    
    # Create a dummy database with the old schema
    conn = sqlite3.connect(test_db)
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT, description TEXT, created_at DATETIME)")
    cursor.execute("INSERT INTO projects VALUES ('proj1', 'Project 1', 'Description 1', '2024-01-01 12:00:00')")
    
    cursor.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, project_id TEXT, title TEXT, description TEXT, status TEXT, result TEXT, created_at DATETIME, completed_at DATETIME)")
    cursor.execute("INSERT INTO tasks VALUES ('task1', 'proj1', 'Task 1', 'Description 1', 'pending', NULL, '2024-01-01 12:00:00', NULL)")
    conn.commit()
    conn.close()

    print(f"Testing migration on {test_db}...")
    migrate_schema(test_db)
    
    # Verify
    conn = sqlite3.connect(test_db)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM projects")
    print(f"Projects in test db: {cursor.fetchall()}")
    cursor.execute("SELECT * FROM tasks")
    print(f"Tasks in test db: {cursor.fetchall()}")
    conn.close()
    
    time.sleep(1.0)
    if os.path.exists(test_db):
        os.remove(test_db)
        print("Test database cleaned up.")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        run_test_migration()
    else:
        migrate_schema()
