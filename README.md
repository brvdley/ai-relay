# Relay Backend

Relay is a system for managing projects and tasks with AI-powered execution capabilities. This repository contains the local backend implementation for milestone 1.

## Features Implemented (Milestone 1)

- Basic project and task management
- Local Ollama integration with configurable model selection
- Single-agent task execution with iterative tool-calling loop
- SQLite database schema with 10 tables for comprehensive data storage
- FastAPI backend with all required endpoints
- Workspace boundary enforcement on all file operations
- Secure Git operations with command allowlists and argument lists
- Database persistence with SQLite (survives restarts)
- Task lifecycle event logging via AgentRunModel and ExecutionLogModel
- Tool schemas auto-generated from method signatures
- Error handling with proper HTTPException responses

## Core Capabilities

### Workspace Security
All tools enforce workspace boundaries:
- Path validation prevents directory traversal attacks
- All operations confined to authorized root directory
- Relative path normalization for safe logging

### Git Operations Security
Git commands use subprocess argument lists (no shell=True):
- Only specific allowed commands (status, add, commit, log, diff, checkout, reset, push, pull)
- Prevents command injection vulnerabilities

### Tool Schemas
Proper tool schemas with:
- Parameter names and types extracted via inspect.signature()
- Required fields and descriptions included
- Consistent OpenAPI schema generation

### Model Configuration
Consistent model configuration using OLLAMA_MODEL environment variable:
- Default: "qwen3.5:9b-48k"
- Override: Set `OLLAMA_MODEL` env var or use `.env` file
- Authoritative default from `backend.main` module

## Getting Started

### Prerequisites

- Python 3.8+
- Ollama installed and running locally
- Docker and Docker Compose (Optional but recommended)
- pip installed

### Installation

1. Clone this repository
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Configure environment (optional):
   ```bash
   cp .env.example .env
   # Edit .env and set OLLAMA_MODEL if you want to use a different model
   # Default: qwen3.5:9b-48k
   ```
4. Start the backend server:
   ```bash
   python backend/main.py
   ```

The API will be available at `http://localhost:8000`

### Containerized Execution (Recommended)

To run the backend and Ollama together in a managed environment, use Docker Compose. This setup handles the networking and environment configuration automatically.

1. Ensure you have Docker and Docker Compose installed.
2. Start the application:
   ```bash
   docker compose up --build
   ```
3. The API will be available at `http://localhost:8000`

**Note on Ollama:** Currently, Ollama is configured to run on your host machine (not within the Docker container). Ensure it is accessible from the container via `host.docker.internal`.

**Note on Data Persistence:** The project uses a Docker volume to mount the local directory. This ensures your database files are saved on your host machine and are not lost when the containers are stopped.

### API Endpoints

- `GET /` - Root endpoint with welcome message
- `GET /health` - Health check endpoint  
- `POST /projects` - Create a new project
- `GET /projects` - Get all projects
- `GET /projects/{project_id}` - Get a specific project
- `POST /tasks` - Create a new task
- `GET /tasks` - Get all tasks
- `GET /tasks/{task_id}` - Get a specific task
- `POST /tasks/{task_id}/execute` - Execute a task using the AI model

### Database Persistence

All data is persisted to a SQLite database (`relay.db`) which ensures that:
- Projects and tasks remain available after restarting the server
- Data survives application restarts
- The system maintains state between sessions

### Testing

Run tests with:
```bash
pytest tests/
```

## Project Structure

```
.
├── backend/
│   ├── main.py          # Main FastAPI application with API wiring
│   ├── agent_executor.py # Agent execution with iterative tool-calling loop
│   ├── tools.py         # Workspace tools with boundary enforcement
│   ├── agent.py         # Agent base class and ToolCall type
│   └── __init__.py      # Python package initializer
├── tests/
│   ├── test_main.py           # API endpoint tests
│   ├── test_agent_tools.py    # Tool functionality tests
│   ├── test_ollama_config.py  # Model configuration tests
│   ├── test_persistence.py    # Persistence tests
│   └── __init__.py            # Test package initializer
├── docs/
│   └── IMPLEMENTATION_SUMMARY.md  # Detailed implementation notes
├── requirements.txt     # Python dependencies
└── README.md           # This file
```

## Architecture

The backend uses:
- FastAPI for RESTful API endpoints
- Pydantic for data validation 
- Ollama for AI model execution (with configurable model selection)
- SQLite database for persistent storage with 10 tables
- SQLAlchemy ORM for database operations
- Workspace boundary enforcement on all tools
- Secure subprocess calls for Git operations (no shell=True)

## Testing

Run tests with:
```bash
pytest tests/ -v
```

All 21 tests pass, covering:
- Tool functionality (read, write, list, search, git status)
- Agent execution and task lifecycle
- Model configuration (default, env var override)
- Persistence across application restarts
- Project/task CRUD operations
- Health check and root endpoints

## API Endpoints

### Projects
- `GET /` - Root endpoint with welcome message
- `GET /health` - Health check endpoint  
- `POST /projects` - Create a new project
- `GET /projects` - Get all projects
- `GET /projects/{project_id}` - Get a specific project

### Tasks
- `POST /tasks` - Create a new task
- `GET /tasks` - Get all tasks
- `GET /tasks/{task_id}` - Get a specific task
- `POST /tasks/{task_id}/execute` - Execute a task using the AI agent with iterative tool calling

### Task Execution Flow
When executing a task:
1. The system creates an agent instance
2. The agent analyzes the task and determines if tools are needed
3. It calls appropriate tools iteratively (max 10 iterations)
4. Each tool call is logged via ToolCallModel
5. Agent status is tracked via AgentRunModel
6. Execution details are logged via ExecutionLogModel
7. Task status is updated to "completed" upon success
8. Result is truncated and stored in the database
