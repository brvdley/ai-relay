import os
import sys
import sqlite3
from datetime import datetime
from sqlalchemy import create_engine, text, MetaData, inspect
from sqlalchemy.orm import sessionmaker
from backend.models import Base

def ensure_all_tables(db_path="relay.db"):
    """
    Ensures all tables defined in models.py exist in the database.
    Creates new tables if they don't exist, adds missing columns to existing tables.
    """
    # Use SQLite-specific engine for direct SQL execution
    sqlite_engine = create_engine(f"sqlite:///{db_path}")
    
    print(f"Ensuring all tables exist on {db_path}...")

    try:
        with sqlite_engine.connect() as conn:
            # First, add new columns to existing 'projects' table
            print("Checking/adding columns to 'projects' table...")
            result = conn.execute(text("""
                PRAGMA table_info(projects)
            """))
            existing_cols = [row[1] for row in result.fetchall()]
            
            # Use SQLite-compatible column definitions (no DEFAULT CURRENT_TIMESTAMP for ALTER TABLE)
            columns_to_add = {
                "updated_at": "DATETIME",  # Will be populated via update later if needed
                "status": "TEXT DEFAULT 'active'",
                "last_activity": "DATETIME"  # Will be populated via update later if needed
            }
            
            for col_name, col_def in columns_to_add.items():
                if col_name not in existing_cols:
                    print(f"  Adding {col_name} column to projects...")
                    conn.execute(text(f"""
                        ALTER TABLE projects ADD COLUMN {col_name} {col_def}
                    """))
                else:
                    print(f"  Column {col_name} already exists.")

            # Add new columns to existing 'tasks' table
            print("Checking/adding columns to 'tasks' table...")
            result = conn.execute(text("""
                PRAGMA table_info(tasks)
            """))
            existing_cols = [row[1] for row in result.fetchall()]
            
            columns_to_add = {
                "priority": "INTEGER DEFAULT 1",
                "started_at": "DATETIME",
                "model_used": "TEXT",
                "retry_count": "INTEGER DEFAULT 0",
                "result": "TEXT"
            }
            
            for col_name, col_def in columns_to_add.items():
                if col_name not in existing_cols:
                    print(f"  Adding {col_name} column to tasks...")
                    conn.execute(text(f"""
                        ALTER TABLE tasks ADD COLUMN {col_name} {col_def}
                    """))
                else:
                    print(f"  Column {col_name} already exists.")

            # Create all tables from models.py if they don't exist
            print("Checking/creating tables from models.py...")
            
            # Get list of tables that should exist based on Base.metadata
            expected_tables = [t.__tablename__ for t in sorted(Base.__subclasses__(), key=lambda x: x.__tablename__)]
            
            result = conn.execute(text("""
                SELECT name FROM sqlite_master WHERE type='table' ORDER BY name
            """))
            existing_tables = [row[0] for row in result.fetchall()]
            
            # Find tables that need to be created (from models but not in DB yet)
            tables_to_create = set(expected_tables) - set(existing_tables)
            
            if tables_to_create:
                print(f"  Creating missing tables: {tables_to_create}")
                
                # Create each missing table using SQLAlchemy's create_table
                for table_class in sorted(Base.__subclasses__(), key=lambda x: x.__tablename__):
                    if table_class.__tablename__ in tables_to_create:
                        print(f"    Creating table '{table_class.__tablename__}'...")
                        from sqlalchemy.schema import CreateTable
                        create_statement = CreateTable(table_class.__table__)
                        conn.execute(text(str(create_statement)))
            else:
                print(f"  All {len(expected_tables)} expected tables already exist.")

            conn.commit()
            print("Table creation/check complete.")
            
    except Exception as e:
        print(f"Error during migration: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def run_test_migration():
    """
    Runs the migration on a temporary database for testing.
    """
    test_db = "test_relay.db"
    if os.path.exists(test_db):
        os.remove(test_db)
    
    # Create a dummy database with minimal schema
    conn = sqlite3.connect(test_db)
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT, description TEXT, created_at DATETIME)")
    cursor.execute("INSERT INTO projects VALUES ('proj1', 'Project 1', 'Description 1', '2024-01-01 12:00:00')")
    
    cursor.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, project_id TEXT, title TEXT, description TEXT)")
    cursor.execute("INSERT INTO tasks VALUES ('task1', 'proj1', 'Task 1', 'Description 1')")
    conn.commit()
    conn.close()

    print(f"Testing migration on {test_db}...")
    
    # First ensure tables exist (including creating new ones)
    from backend.models import Base as TestBase
    engine = create_engine(f"sqlite:///{test_db}")
    MetaData.reflect(bind=engine, include_schemas=True)
    Base.metadata.create_all(engine)
    
    print("All tables now created in test db.")
    
    # Verify
    conn = sqlite3.connect(test_db)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    all_tables = [row[0] for row in cursor.fetchall()]
    print(f"Tables in test db: {all_tables}")
    
    time.sleep(1.0)
    if os.path.exists(test_db):
        os.remove(test_db)
        print("Test database cleaned up.")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        run_test_migration()
    else:
        ensure_all_tables()
