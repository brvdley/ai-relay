# Milestone 1 Audit Progress

## Requirements Checklist

| Requirement | Status | File(s) | Notes |
| :--- | :--- | :--- | :--- |
| Basic project and task management | PARTIAL | `backend/main.py` | Core CRUD endpoints exist, but the database models for Projects and Tasks are missing several required fields (e.g., `status`, `priority`, `updated_at`). |
| SQLite database schema with all tables | BROKEN | `backend/main.py` | Only 2 out of 10 required tables are implemented. 8 major tables (e.g., `agents`, `providers`, `checkpoints`, `execution_logs`) are missing. |
| FastAPI backend with core endpoints | COMPLETE | `backend/main.py` | Core endpoints for project/task management are present. |
| Local Ollama integration | COMPLETE | `backend/main.py` | Integration via `ollama.generate` is functional and uses configurable environment variables. |
| Single functional tool-using agent | MISSING | N/A | No agent logic is implemented. `execute_task` is a direct LLM call and does not support tools or planning. |
| Basic workspace operations | MISSING | N/A | There is no logic for file system operations or workspace management. |
| Git checkpointing functionality | MISSING | N/A | No Git integration or checkpointing logic is present. |
| Execution logging | MISSING | N/A | No execution logging system or table exists. |

## Detailed Findings

### 1. Database Schema
The current implementation in `backend/main.py` only defines:
- `ProjectModel` (Missing: `updated_at`, `status`, `last_activity`)
- `TaskModel` (Missing: `priority`, `started_at`, `model_used`, `retry_count`)

The `RELAY_PLAN.md` requires 10 tables. The following tables are completely missing:
- `agents`
- `agent_tasks`
- `providers`
- `provider_configs`
- `checkpoints`
- `agent_runs`
- `execution_logs`
- `task_events`

### 2. Agent Logic
The `execute_task` endpoint in `backend/main.py` is a direct call to the Ollama API. It does not involve an "agent" that can:
- Plan tasks.
- Use tools (file system, terminal).
- Handle error loops.

### 3. Workspace and Git
There is no code currently handling file system operations or Git interactions. This is a significant gap for Milestone 1.

### 4. Persistence Verification
- `tests/test_persistence.py` confirms that data is correctly saved to `relay.db` and can be retrieved via the API.
- The `demo_persistence.py` script confirms that the database file `relay.db` is correctly maintained.

## Prioritized Remaining Milestone 1 Work

1. **Database Schema Expansion**: Implement all 10 tables and the missing fields for `projects` and `tasks`.
2. **Agent Infrastructure**: Implement the `Agent` base class and a basic single tool-using agent.
3. **Workspace Tools**: Develop the core file system tools (read, write, list) that the agent will use.
4. **Execution Logging**: Implement the `execution_logs` table and logic to capture every action the agent takes.
5. **Git Integration**: Implement basic git checkpointing (commit, rollback).
6. **Agentic Execution**: Refactor the `execute_task` endpoint to use the newly developed agent engine instead of a direct Ollama call.

## Proposed Database Implementation Plan

### 1. Target Schema Design (Milestone 1)
I will implement the following 10 tables as specified in `RELAY_PLAN.md`, optimized for Milestone 1 requirements. All tables will use UUIDs (as strings) for primary keys.

| Table | Fields | Constraints & Defaults |
| :--- | :--- | :--- |
| **projects** | `id` (PK), `name`, `description`, `created_at`, `updated_at`, `status`, `last_activity` | `id` (String, Index), `status` (String, Default: 'active') |
| **tasks** | `id` (PK), `project_id` (FK), `title`, `description`, `status`, `priority`, `created_at`, `started_at`, `completed_at`, `model_used`, `retry_count` | `project_id` (FK to `projects.id`), `priority` (Int, Default: 1), `status` (String, Default: 'pending'), `retry_count` (Int, Default: 0) |
| **agents** | `id` (PK), `name`, `type`, `project_id` (FK), `created_at`, `status` | `project_id` (FK to `projects.id`) |
| **agent_tasks**| `id` (PK), `agent_id` (FK), `task_id` (FK), `assigned_at`, `completed_at`, `result` | `agent_id` (FK), `task_id` (FK), `id` (UUID String) |
| **providers** | `id` (PK), `name`, `type`, `status`, `capabilities` (JSON), `configured`, `last_heartbeat`, `quota_used`, `quota_limit`, `last_successful_request`, `last_failure`, `cooldown_until`, `circuit_breaker_state` | `capabilities` (JSON field) |
| **provider_configs**| `id` (PK), `provider_id` (FK), `config_key`, `config_value` | `provider_id` (FK to `providers.id`), `config_key` (Unique per `provider_id`) |
| **checkpoints** | `id` (PK), `task_id` (FK), `type`, `data` (BLOB), `git_commit_hash`, `created_at`, `description` | `task_id` (FK to `tasks.id`), `type` (Enum: agent_state/model_state), `git_commit_hash` (Nullable) |
| **agent_runs** | `id` (PK), `task_id` (FK), `agent_id` (FK), `provider_id` (FK), `model_name`, `started_at`, `completed_at`, `status`, `error_message`, `output`, `retry_count` | `task_id` (FK), `agent_id` (FK), `provider_id` (FK) |
| **execution_logs**| `id` (PK), `agent_run_id` (FK), `action`, `tool_name`, `input_data`, `output_data`, `timestamp`, `duration_seconds` | `agent_run_id` (FK to `agent_runs.id`) |
| **task_events** | `id` (PK), `task_id` (FK), `event_type`, `old_status`, `new_status`, `description`, `created_at` | `task_id` (FK to `tasks.id`) |

#### 2. Existing ID Compatibility
*   **Discovery**: The current `projects` and `tasks` tables use `VARCHAR` as the primary key type.
*   **Preservation Strategy**: To ensure zero data loss, I will preserve the existing IDs in the current records. I will not force a conversion of existing IDs to UUIDs. New records created after the migration will use UUIDs as the default primary key format.

#### 3. Architectural Clarifications
*   **Agent Assignment vs. Execution**:
    *   `agent_tasks` represents the *assignment* of a task to a specific agent (e.g., "Agent A is assigned to Task X").
    *   `agent_runs` represents individual *execution attempts* (e.g., "Agent A attempted Task X (Run 1), failed, then attempted Task X (Run 2)").
    *   `agent_tasks` uses a unique UUID primary key to support multiple assignments over time for the same agent-task pair.
*   **Checkpoint Strategy**:
    *   **SQLite (`checkpoints` table)**: Stores the serialized internal state of the agent's reasoning loop (e.g., current tool being processed, local variable state).
    *   **Git Reference**: The `git_commit_hash` field provides a link to the repository state.
    *   **Restoration**: A task can be restored by first checking out the `git_commit_hash` and then injecting the serialized agent state from the `checkpoints` table into the agent's execution context.
*   **Security**: `provider_configs` will store references to secrets (e.g., environment variable names or path references) rather than storing API keys or tokens in plaintext.

#### 4. Migration Management
*   **Safety**: I will implement a 5-step migration process:
    1.  **Backup**: Copy `relay.db` to `relay.db.bak` (including WAL files if present).
    2.  **Model Update**: Update SQLAlchemy models with new fields, ensuring they are nullable or have defaults to avoid breaking existing records.
    3.  **Schema Update**: Use a Python-based migration script to execute `ALTER TABLE` and `CREATE TABLE` commands.
    4.  **Migration Versioning**: Maintain a `schema_migrations` table to track successfully applied scripts and prevent double-application.
    5.  **Rollback**: If any step fails, the script will restore the backup from step 1.
*   **SQLite Configuration**: I will ensure `PRAGMA foreign_keys = ON;` is executed on every connection during migration and testing.
*   **Validation**: The migration will be tested against a temporary SQLite database pre-populated with representative existing records before being applied to the production `relay.db`.

#### 5. Verification Plan (Tests)
*   **Schema Integrity**: Verify all 10 tables exist with correct primary keys and foreign key constraints.
*   **Foreign Key Constraints**: Test that illegal IDs (e.g., `project_id` not in `projects`) correctly trigger a constraint violation.
*   **Migration Safety**: A test verifying that the migration script preserves existing records while adding new columns/tables.
*   **Persistence**: Updated `test_persistence.py` to verify all new fields are correctly saved and retrieved.
*   **JSON Integrity**: Verify that the `capabilities` JSON field correctly handles valid/invalid data.

#### 6. Unresolved Architectural Decisions
*   **Secret Management**: Should we integrate with a specific secret manager or stick to environment variable references for Milestone 1? (Recommended: Environment variable references).
*   **Checkpoint Blob Size**: Determine if standard SQLite BLOB types are sufficient for large agent states or if external file storage is needed. (Recommended: SQLite BLOB for now).
