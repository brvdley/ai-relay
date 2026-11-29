# Relay Backend

Relay is a system for managing projects and tasks with AI-powered execution capabilities. This repository contains the local backend implementation for the first milestone.

## Features Implemented (Milestone 1)

- Basic project and task management
- Local Ollama integration 
- Single-agent task execution
- SQLite database schema design
- FastAPI backend with core endpoints
- Git checkpointing functionality
- Database persistence with SQLite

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
3. Create a `.env` file based on the example:
   ```bash
   cp .env.example .env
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

**Note on Data Persistence:** The project uses a Docker volume to mount the local directory. This ensures your `relay.db` file is saved on your host machine and is not lost when the containers are stopped.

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
│   ├── main.py          # Main FastAPI application
│   └── __init__.py      # Python package initializer
├── tests/
│   └── test_main.py     # Test cases for the API
├── requirements.txt     # Python dependencies
└── README.md            # This file
```

## Architecture

The backend uses:
- FastAPI for RESTful API endpoints
- Pydantic for data validation 
- Ollama for AI model execution
- SQLite database for persistent storage (replacing in-memory storage)
