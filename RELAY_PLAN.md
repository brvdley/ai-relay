# Relay Architecture Plan

## Executive Summary

This document outlines the overall architecture for Relay, a local-first autonomous AI development platform that integrates local inference with cloud providers. The system is designed to be modular, resilient, and extensible while maintaining a focus on developer productivity and autonomy.

## System Architecture

### High-Level Architecture Overview

The system follows a layered architecture approach with clear separation of concerns:

1. **Presentation Layer** - React/TypeScript frontend UI
2. **API Layer** - FastAPI backend services  
3. **Core Logic Layer** - Agent orchestration and business logic
4. **Integration Layer** - Provider adapters for AI, file system, databases
5. **Storage Layer** - SQLite database and local file storage

### Component Responsibilities

#### 1. Frontend (React/TypeScript)
- User interface for dashboard, project management, task monitoring
- Real-time status updates
- Configuration management
- Visual debugging tools

#### 2. Backend (FastAPI Python)
- RESTful API endpoints
- Task queuing and execution management
- Model routing logic
- Database interactions
- Provider status monitoring

#### 3. Agent Engine
- Task planning and decomposition
- Autonomous agent execution lifecycle management
- Code generation, testing, debugging
- Knowledge management and learning

#### 4. Provider Adapters
- Local Ollama integration
- Cloud AI provider integrations (free-tier options)
- Dynamic capability detection and reporting
- Rate limiting and quota management

#### 5. Storage Layer (SQLite)
- Project metadata and task tracking
- Agent state and checkpointing
- Provider status monitoring
- Configuration settings
- Log storage for debugging

## Database Schema

### Core Tables

1. **projects**
   - id: UUID, primary key
   - name: string
   - description: text
   - created_at: datetime
   - updated_at: datetime
   - status: string (active/inactive)
   - last_activity: datetime

2. **tasks**
   - id: UUID, primary key
   - project_id: UUID, foreign key to projects
   - title: string
   - description: text
   - status: string (pending/running/completed/failed)
   - priority: integer
   - created_at: datetime
   - started_at: datetime
   - completed_at: datetime
   - model_used: string
   - retry_count: integer

3. **agents**
   - id: UUID, primary key
   - name: string
   - type: string (planner/researcher/implementer/debugger)
   - project_id: UUID, foreign key to projects
   - created_at: datetime
   - status: string (active/inactive)

4. **agent_tasks**
   - agent_id: UUID, foreign key to agents
   - task_id: UUID, foreign key to tasks
   - assigned_at: datetime
   - completed_at: datetime
   - result: text

5. **providers**
   - id: UUID, primary key
   - name: string
   - type: string (local/cloud)
   - status: string (active/inactive/unavailable)
   - capabilities: json
   - configured: boolean
   - last_heartbeat: datetime
   - quota_used: integer
   - quota_limit: integer
   - last_successful_request: datetime
   - last_failure: datetime
   - cooldown_until: datetime
   - circuit_breaker_state: string (open/closed/half_open)

6. **provider_configs**
   - id: UUID, primary key
   - provider_id: UUID, foreign key to providers
   - config_key: string
   - config_value: text

7. **checkpoints**
   - id: UUID, primary key
   - task_id: UUID, foreign key to tasks
   - type: string (agent_state/model_state)
   - data: blob (serialized state)
   - created_at: datetime
   - description: text

8. **agent_runs**
   - id: UUID, primary key
   - task_id: UUID, foreign key to tasks
   - agent_id: UUID, foreign key to agents  
   - provider_id: UUID, foreign key to providers
   - model_name: string
   - started_at: datetime
   - completed_at: datetime
   - status: string (pending/running/completed/failed)
   - error_message: text
   - output: text
   - retry_count: integer

9. **execution_logs**
   - id: UUID, primary key
   - agent_run_id: UUID, foreign key to agent_runs
   - action: string (tool_call/code_generation/test_execution/debug)
   - tool_name: string (if applicable)
   - input_data: text
   - output_data: text
   - timestamp: datetime
   - duration_seconds: float

10. **task_events**
    - id: UUID, primary key
    - task_id: UUID, foreign key to tasks
    - event_type: string (status_change/timeout/error/retry)
    - old_status: string
    - new_status: string
    - description: text
    - created_at: datetime

## Component Boundaries and Database Relationships

### Database Relationships

- **projects** ↔ **tasks**: One-to-many (Each project can contain many tasks)
- **tasks** ↔ **agent_tasks**: Many-to-many (A task can be assigned to multiple agents, an agent can handle multiple tasks)
- **agents** ↔ **agent_tasks**: Many-to-many (Through agent_tasks bridge table)
- **tasks** ↔ **checkpoints**: One-to-many (Each task can have multiple checkpoints)  
- **tasks** ↔ **agent_runs**: One-to-many (Each task can have multiple execution runs)
- **providers** ↔ **agent_runs**: One-to-many (Each provider can be used for many agent runs)
- **agents** ↔ **agent_runs**: One-to-many (Each agent can perform many runs)
- **agent_runs** ↔ **execution_logs**: One-to-many (Each run has many log entries)
- **tasks** ↔ **task_events**: One-to-many (Each task can have multiple lifecycle events)

### Implementation Notes

1. All database models will use UUID primary keys for consistency and security
2. Foreign key relationships will be enforced with proper constraints
3. Timestamps will be automatically generated by the system for audit trails  
4. Status fields will use enumerated values with clear definitions
5. JSON fields will utilize PostgreSQL JSONB or SQLite JSON types when available

## Provider Adapter Design

### Adapter Pattern Structure

All provider integrations will use the adapter pattern with a common interface:

```python
class ProviderAdapter(ABC):
    @abstractmethod
    def get_capabilities(self) -> dict:
        pass
        
    @abstractmethod
    def execute_task(self, task: Task) -> str:
        pass
        
    @abstractmethod
    def is_available(self) -> bool:
        pass
        
    @abstractmethod
    def get_quota_info(self) -> dict:
        pass
```

### Quota Information Handling

Provider quota information will support reported, estimated, and unknown/unavailable values:

1. **Reported values** - Providers that actively expose quota usage and limits
2. **Estimated values** - Providers where quota is calculated based on known parameters
3. **Unknown/Unavailable** - Providers that do not expose quota information or cannot provide it

A provider with missing quota information must not be automatically marked as unavailable, as the system should still attempt to use it when appropriate.

### Execution Results Structure

The execution results will support structured status, output, errors, provider/model identifiers, execution duration, and optional token/usage metadata:

```python
class ExecutionResult:
    status: str  # success/failure/timeout
    output: str
    error: str | None
    provider_id: str
    model_name: str
    duration_seconds: float
    usage_metadata: dict | None  # tokens, cost, etc.
```

### Specific Implementations

1. **OllamaAdapter** (Local)
   - Integrates with local Ollama instance
   - Handles model management
   - Manages local inference capacity

2. **FreeTierProviderAdapters**
   - OpenCode provider integrations
   - Cloud AI services with free tiers
   - Rate limiting and quota tracking

## Model Routing Logic

### Routing Strategy

The routing engine will explicitly consider:

1. **Task Requirements** - Direct capability specifications from task description
2. **Provider Availability** - Current health status and circuit breaker states  
3. **Model Configuration** - Explicit model selection parameters
4. **Task Type** - Different task types require different capabilities

```python
def select_best_provider(task: Task, available_providers: List[Provider]) -> Provider:
    # Check provider capabilities against task requirements
    # Prefer providers with required capabilities
    # Consider availability and health status
    # Apply fallback logic for unmet requirements or provider failures
    pass
```

### Fallback Mechanism
- Explicit fallback when primary provider is unavailable, at quota limit, or has insufficient capability
- Graceful degradation of functionality instead of complex scoring algorithms

## Agent Execution Lifecycle

### Single Tool-Using Agent

**Core Agent (Agent 1.0)**
- **Purpose**: Execute tool-using operations with basic file/workspace management
- **Capabilities**: 
  - Code generation with specific tools
  - File read/write operations  
  - Terminal/command execution
  - Test execution and parsing results
  - Basic error handling

### Lifecycle Steps

1. Task assignment to agent
2. Agent initialization and workspace setup  
3. Tool operation execution with logging
4. Result collection and validation
5. Error handling and recovery
6. Completion/checkout reporting

## Workspace and Execution Reliability

### Tool Execution Lifecycle

1. **Preparation Phase**
   - Validate tool availability
   - Check workspace permissions
   - Set up execution environment
   
2. **Execution Phase**  
   - Execute tool with parameters
   - Monitor for timeouts
   - Capture input/output streams
   
3. **Analysis Phase**
   - Parse tool output results
   - Validate success/failure status
   - Handle errors gracefully
   - Log execution details

### Workspace Restrictions

1. **Security Boundaries**
   - Containerized workspace access
   - File operation restrictions
   - Sandbox environment for commands
   - No direct system access

2. **Execution Constraints**  
   - Command timeout limits (configurable)
   - Memory and CPU usage monitoring
   - Output size limitations
   - Resource tracking

### Testing and Repair Logic

1. **Test Execution**
   - Automatic test suite discovery
   - Test execution with timeout handling
   - Result parsing and validation
   
2. **Repair Loops**
   - Bounded retry attempts (configurable limit)
   - Failure analysis and context capture
   - Repair loop termination conditions

### Git Checkpoints and Recovery  

1. **Checkpoint Strategy**
   - Git commit-based checkpointing
   - Repository state consistency verification  
   - Automatic rollback capability for failed tasks
   
2. **Durable Application State**
   - Persist task context and execution status
   - Store tool calls and results
   - Track files changed during execution
   - Maintain Git checkpoint references
   - Do not make recovery dependent on serializing or restoring a model's internal reasoning state

3. **Recovery Mechanisms**
   - Restart from last safe git state
   - Task status recovery with agent context
   - Error boundary isolation

### Result Verification

1. **Verification Process**
   - Verified results (with tests passing)
   - Unverified results (with warning indicators)  
   - Clear distinction in reporting
   - Manual confirmation for critical decisions

## Development Milestones

### Phase 1: Foundation (Milestone 1)
**Core infrastructure**
- Basic project and task management
- SQLite database schema with all tables
- FastAPI backend with core endpoints
- Local Ollama integration  
- Single functional tool-using agent
- Basic workspace operations
- Git checkpointing functionality
- Execution logging

### Phase 2: Core Functionality (Milestone 2)
**Operations and Execution**
- Workspace file reading/writing capabilities
- Command terminal execution with timeouts
- Test execution and result parsing
- Repair loop implementation
- Agent error handling and recovery
- Comprehensive logging system

### Phase 3: Reliability (Milestone 3)
**Robustness and Monitoring**
- Complete checkpoint and recovery framework
- Advanced error reporting and debugging
- Enhanced Git integration for state management
- Agent execution history tracking 
- Task lifecycle event logging

### Phase 4: Provider Integration (Milestone 4)
**Modular Cloud Providers**
- Free-tier OpenCode provider support  
- Provider status monitoring
- Resource utilization tracking
- Quota and rate-limiting handling
- Fallback mechanism implementation
- Provider health tracking

### Phase 5: Routing & Advanced Features (Milestone 5) 
**Intelligent Operations**
- Model routing algorithm based on explicit requirements
- Provider availability and capability checking
- Circuit breaker state management
- Fallback chain configuration
- Health-based routing decisions

### Phase 6: Advanced Features (Milestone 6)
**Enhanced Capabilities**
- Independent code review and verification agents  
- Multi-agent orchestration capabilities
- Advanced autonomous behavior patterns
- Performance optimization

### Phase 7: Interface and UX (Milestone 7)
**User Experience**
- React dashboard development
- Project monitoring and task tracking visualization
- Provider status indicators
- Error reporting and debugging tools

## Technical Risks and Testing Requirements

### Technical Risks

1. **Provider Integration Complexity**
   - Quota information unreliability across providers
   - Different provider APIs requiring adapter customization
   - Circuit breaker state management

2. **Execution Reliability**  
   - Command timeouts and memory issues in sandboxed execution
   - File system access restrictions with workspace boundaries
   - Error recovery consistency across different agent types

3. **Agent State Management**
   - Complex checkpointing scenarios with multiple partial failures
   - Repository state conflicts during recovery operations
   - Data consistency between SQLite and Git systems

### Testing Requirements

#### Unit Tests
- Provider adapter contracts and capability validation
- Routing decision logic accuracy for explicit requirements
- Tool execution lifecycle components (setup, execute, analyze)
- Database interaction patterns for all tables
- Agent error handling scenarios

#### Integration Tests  
- Full agent task execution flows with different providers
- End-to-end workflow completion from task to result
- Provider fallback behavior during failures
- Checkpointing and recovery functionality

#### System Tests
- Concurrent execution of multiple tasks
- Recovery from various interruption points
- Stress testing under resource constraints
- Performance monitoring during operations  

--- 

This architecture provides a solid foundation for an autonomous AI development platform that leverages local computing resources while providing seamless integration with cloud providers and advanced agent-based workflows. The modular design ensures extensibility and maintainability as new features are added.