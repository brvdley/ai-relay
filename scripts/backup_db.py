import shutil
import os
import sys
from datetime import datetime
from pathlib import Path

def backup_db():
    """
    Creates a backup of the relay.db database.
    Handles SQLite WAL files by copying the main database and associated WAL/SHM files.
    """
    db_file = Path("relay.db")
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    backup_dir = Path("backups") / timestamp
    
    if not backup_dir.parent.exists():
        backup_dir.parent.mkdir(parents=True, exist_ok=True)
        
    if not db_file.exists():
        print(f"Error: {db_file} not found.")
        return False
    
    print(f"Backing up {db_file} to {backup_dir}...")
    
    backup_dir.mkdir(parents=True, exist_ok=True)
    
    # Copy the main database file
    shutil.copy2(db_file, backup_dir / "relay.db")
    
    # Copy WAL and SHM files if they exist
    for extra in ["relay.db-wal", "relay.db-shm"]:
        extra_path = db_file.parent / extra
        if extra_path.exists():
            shutil.copy2(extra_path, backup_dir / extra)
            
    print(f"Backup completed successfully.")
    return True

if __name__ == "__main__":
    if backup_db():
        sys.exit(0)
    else:
        sys.exit(1)
