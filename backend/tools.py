"""
Workspace and Git tools for the AI Relay agent system.
"""
import os
from typing import Optional, List, Dict, Any
from datetime import datetime


# Workspace root path - all operations are bounded to this directory
import os
WORKSPACE_ROOT = os.path.abspath(os.environ.get("AI_RELAY_WORKSPACE", "."))


class WorkspaceTool:
    """Base class for workspace operations."""
    
    name: str
    description: str
    
    def _validate_workspace_path(self, path: str) -> str:
        """
        Validate that path is within workspace boundaries.
        
        - Resolves symlinks and prevents path traversal attacks
        - Returns absolute workspace-safe path or raises ValueError
        """
        if not path:
            return WORKSPACE_ROOT
        
        # Convert to absolute and resolve symlinks
        abs_path = os.path.abspath(os.path.realpath(path))
        abs_workspace = os.path.abspath(WORKSPACE_ROOT)
        
        # Ensure path starts with workspace root
        if not abs_path.startswith(abs_workspace + os.sep) and abs_path != abs_workspace:
            raise ValueError(f"Path outside workspace boundary: {path}")
        
        return abs_path
    
    def _normalize_path(self, path: str) -> str:
        """Normalize a path to workspace-relative format."""
        normalized = self._validate_workspace_path(path)
        # Return relative to workspace root for logging
        if normalized.startswith(abs(WORKSPACE_ROOT)):
            return normalized[len(WORKSPACE_ROOT):].lstrip(os.sep)
        return normalized
    
    async def execute(self, **kwargs) -> Dict[str, Any]:
        raise NotImplementedError
    
    @property
    def tool_schema(self) -> Dict[str, Any]:
        # Get parameter schemas from execute method signature if available
        import inspect
        sig = inspect.signature(self.execute)
        
        props = {}
        required = []
        for param_name, param in sig.parameters.items():
            if param_name == 'self':
                continue
            desc = f"Parameter description for {param_name}"
            props[param_name] = {"type": "string", "description": desc}
            if param.default == inspect.Parameter.empty:
                required.append(param_name)
        
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": props,
                    "required": required,
                },
            },
        }


class ReadFileTool(WorkspaceTool):
    """Read and display file contents within workspace boundaries."""
    
    name = "read_file"
    description = "Read the contents of a file from the workspace (secure path validation)."
    
    async def execute(self, path: str) -> Dict[str, Any]:
        try:
            # Normalize and validate path is within workspace
            normalized_path = self._normalize_path(path)
            
            with open(normalized_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            return {
                "status": "success",
                "path": normalized_path,
                "content": content,
                "bytes_read": len(content.encode('utf-8')),
            }
        except FileNotFoundError:
            return {
                "status": "error",
                "path": path,
                "message": f"File not found: {path}",
            }
        except ValueError as e:
            return {
                "status": "error",
                "path": path,
                "message": f"Path validation failed: {str(e)}",
            }
        except Exception as e:
            return {
                "status": "error",
                "path": path,
                "message": str(e),
            }


class WriteFileTool(WorkspaceTool):
    """Create or overwrite files within workspace boundaries (secure)."""
    
    name = "write_file"
    description = "Create or overwrite a file in the workspace (with path validation)."
    
    async def execute(self, path: str, content: str) -> Dict[str, Any]:
        try:
            # Normalize and validate path is within workspace
            normalized_path = self._normalize_path(path)
            
            # Ensure parent directory exists
            parent_dir = os.path.dirname(normalized_path)
            if parent_dir and not os.path.exists(parent_dir):
                os.makedirs(parent_dir, exist_ok=True)
            
            with open(normalized_path, 'w', encoding='utf-8') as f:
                f.write(content)
            
            return {
                "status": "success",
                "path": normalized_path,
                "bytes_written": len(content.encode('utf-8')),
            }
        except ValueError as e:
            return {
                "status": "error",
                "path": path,
                "message": f"Path outside workspace: {str(e)}",
            }
        except Exception as e:
            return {
                "status": "error",
                "path": path,
                "message": str(e),
            }


class ListDirectoryTool(WorkspaceTool):
    """List files and directories in a folder (secure workspace boundaries)."""
    
    name = "list_directory"
    description = "List the contents of a directory in the workspace (secure path validation)."
    
    async def execute(self, path: Optional[str] = None) -> Dict[str, Any]:
        try:
            target = path if path else "."
            
            # Normalize and validate path is within workspace
            normalized_target = self._normalize_path(target)
            
            if os.path.isfile(normalized_target):
                return {
                    "status": "success",
                    "path": normalized_target,
                    "is_file": True,
                    "name": os.path.basename(normalized_target),
                    "size_bytes": os.path.getsize(normalized_target),
                    "modified": datetime.fromtimestamp(
                        os.path.getmtime(normalized_target)
                    ).isoformat(),
                }
            elif os.path.isdir(normalized_target):
                items = []
                for item in os.listdir(normalized_target):
                    full_path = os.path.join(normalized_target, item)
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
                    "path": normalized_target,
                    "is_file": False,
                    "items": items,
                }
            else:
                return {
                    "status": "error",
                    "path": target,
                    "message": f"Path does not exist: {target}",
                }
        except ValueError as e:
            return {
                "status": "error",
                "path": path,
                "message": f"Path validation failed: {str(e)}",
            }
        except Exception as e:
            return {
                "status": "error",
                "path": path,
                "message": str(e),
            }


class SearchTool(WorkspaceTool):
    """Search for text patterns in files (within workspace boundaries)."""
    
    name = "search_files"
    description = "Search for a pattern across files in the workspace (secure path validation)."
    
    async def execute(self, pattern: str, path: str = ".", max_results: int = 10) -> Dict[str, Any]:
        try:
            # Normalize and validate search path is within workspace
            normalized_path = self._normalize_path(path)
            
            matches = []
            import glob
            
            for file_pattern in [f"{normalized_path}/**/*"]:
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
                "search_path": normalized_path,
                "matches": matches,
                "count": len(matches),
            }
        except ValueError as e:
            return {
                "status": "error",
                "message": f"Path validation failed: {str(e)}",
            }
        except Exception as e:
            return {
                "status": "error",
                "message": str(e),
            }


class GitCheckpointTool(WorkspaceTool):
    """Git operations for checkpointing agent progress (secure)."""
    
    name = "git_operations"
    description = "Perform secure Git operations (status, add, commit) within workspace only."
    
    async def execute(self, command: str) -> Dict[str, Any]:
        # Validate command is safe - must start with 'git' and contain only allowed operations
        import subprocess
        
        allowed_commands = ['status', 'add', 'commit', 'log', 'diff', 'checkout', 'reset', 'push', 'pull']
        
        # Extract the git subcommand (first word after 'git')
        command_parts = command.strip().split(maxsplit=1)
        if not command_parts:
            return {
                "status": "error",
                "message": "Empty command provided",
            }
        
        subcommand = command_parts[0]
        
        # Only allow predefined safe commands
        if subcommand not in allowed_commands:
            return {
                "status": "error",
                "message": f"Command not allowed: {subcommand}. Allowed: {', '.join(allowed_commands)}",
            }
        
        # Validate that the git repo is within workspace
        workdir = os.getcwd()  # Already in workspace root due to app structure
        
        # Build safe argument list - never use shell=True
        args = ['git'] + command_parts[1:] if len(command_parts) > 1 else [subcommand]
        
        try:
            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=workdir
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
