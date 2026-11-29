"""
Workspace and Git tools for the AI Relay agent system.
"""
import os
from typing import Optional, List, Dict, Any
from datetime import datetime


class WorkspaceTool:
    """Base class for workspace operations."""
    
    name: str
    description: str
    
    async def execute(self, **kwargs) -> Dict[str, Any]:
        raise NotImplementedError
    
    @property
    def tool_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {},
                },
            },
        }


class ReadFileTool(WorkspaceTool):
    """Read and display file contents."""
    
    name = "read_file"
    description = "Read the contents of a file from the workspace."
    
    async def execute(self, path: str) -> Dict[str, Any]:
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            return {
                "status": "success",
                "path": path,
                "content": content,
                "bytes_read": len(content.encode('utf-8')),
            }
        except FileNotFoundError:
            return {
                "status": "error",
                "path": path,
                "message": f"File not found: {path}",
            }
        except Exception as e:
            return {
                "status": "error",
                "path": path,
                "message": str(e),
            }


class WriteFileTool(WorkspaceTool):
    """Read and display file contents."""
    
    name = "write_file"
    description = "Create or overwrite a file in the workspace."
    
    async def execute(self, path: str, content: str) -> Dict[str, Any]:
        try:
            # Ensure parent directory exists
            parent_dir = os.path.dirname(path)
            if parent_dir and not os.path.exists(parent_dir):
                os.makedirs(parent_dir, exist_ok=True)
            
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            
            return {
                "status": "success",
                "path": path,
                "bytes_written": len(content.encode('utf-8')),
            }
        except Exception as e:
            return {
                "status": "error",
                "path": path,
                "message": str(e),
            }


class ListDirectoryTool(WorkspaceTool):
    """List files and directories in a folder."""
    
    name = "list_directory"
    description = "List the contents of a directory or file details."
    
    async def execute(self, path: Optional[str] = None) -> Dict[str, Any]:
        try:
            target = path if path else "."
            
            if os.path.isfile(target):
                return {
                    "status": "success",
                    "path": target,
                    "is_file": True,
                    "name": os.path.basename(target),
                    "size_bytes": os.path.getsize(target),
                    "modified": datetime.fromtimestamp(
                        os.path.getmtime(target)
                    ).isoformat(),
                }
            elif os.path.isdir(target):
                items = []
                for item in os.listdir(target):
                    full_path = os.path.join(target, item)
                    stat_info = os.stat(full_path)
                    items.append({
                        "name": item,
                        "is_dir": os.path.isdir(full_path),
                        "size_bytes": stat_info.st_size,
                        "modified": datetime.fromtimestamp(
                            stat_info.st_mtime
                        ).isoformat(),
                    })
                
                return {
                    "status": "success",
                    "path": target,
                    "is_file": False,
                    "items": items,
                }
            else:
                return {
                    "status": "error",
                    "path": target,
                    "message": f"Path does not exist: {target}",
                }
        except Exception as e:
            return {
                "status": "error",
                "path": path,
                "message": str(e),
            }


class SearchTool(WorkspaceTool):
    """Search for text patterns in files."""
    
    name = "search_files"
    description = "Search for a pattern across files in a directory."
    
    async def execute(self, pattern: str, path: str = ".", max_results: int = 10) -> Dict[str, Any]:
        try:
            import glob
            
            matches = []
            patterns_to_search = [f"{path}/**/*"]
            
            for file_pattern in patterns_to_search:
                for file_path in glob.glob(file_pattern, recursive=True):
                    if not os.path.isfile(file_path):
                        continue
                    
                    try:
                        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                            lines = f.readlines()
                            
                        for line_num, line in enumerate(lines, 1):
                            if pattern.lower() in line.lower():
                                matches.append({
                                    "file": file_path,
                                    "line": line_num,
                                    "content": line.rstrip(),
                                })
                    except Exception:
                        continue
                    
                    if len(matches) >= max_results:
                        break
            
            return {
                "status": "success",
                "pattern": pattern,
                "search_path": path,
                "matches": matches,
                "count": len(matches),
            }
        except Exception as e:
            return {
                "status": "error",
                "message": str(e),
            }


class GitCheckpointTool(WorkspaceTool):
    """Git operations for checkpointing agent progress."""
    
    name = "git_operations"
    description = "Perform Git operations (status, add, commit, checkout, reset)."
    
    async def execute(self, command: str) -> Dict[str, Any]:
        import subprocess
        
        # Validate command starts with 'git'
        if not command.strip().startswith('git'):
            return {
                "status": "error",
                "message": "Command must be a valid git command (must start with 'git')",
            }
        
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            return {
                "status": "success" if result.returncode == 0 else "error",
                "command": command,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "return_code": result.returncode,
            }
        except subprocess.TimeoutExpired:
            return {
                "status": "error",
                "message": f"Command timed out after 30s: {command}",
            }
        except Exception as e:
            return {
                "status": "error",
                "message": str(e),
            }


# Register all available tools
WORKSPACE_TOOLS = [
    ReadFileTool(),
    WriteFileTool(),
    ListDirectoryTool(),
    SearchTool(),
    GitCheckpointTool(),
]
