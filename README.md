# DevAgent Lab

Autonomous AI Website Coding Agent powered by a
custom Agent Harness and LangGraph.

## Objective

Generate complete responsive websites from natural
language instructions.

## Core Capabilities

- Autonomous task planning
- HTML, Tailwind CSS and JavaScript generation
- File creation and modification
- Context and token management
- Website validation
- Automatic error recovery
- Live website preview
- Project source code download

## Technology Stack

- Python
- LangGraph
- OpenAI
- FastAPI
- React
- Tailwind CSS
- Playwright
- Docker
- AWS EC2

## Development Status

Phase 1 - System Architecture and Core Agent Harness

Currently under development.

## Scope

Static responsive websites without backend or
database integration.

## Agent Harness Architecture

DevAgent Lab uses a custom Agent Harness built
on top of LangGraph.

Core components:

- Agent Runtime
- Task Manager
- Workspace Manager
- Task Planner
- Context Manager
- Token Manager
- Tool Manager
- Coding Agent

The execution workflow supports autonomous
planning, tool execution, conditional routing,
token tracking, execution limits and source
file verification.

## Running the Agent

    python main.py

## Automated Tests

    python -m pytest tests/ -v

## Integration Evaluation

Run a single evaluation case:

    python -m evaluations.run_evaluation --case TC001

Run all evaluation cases:

    python -m evaluations.run_evaluation --all

Evaluation reports are generated in the
reports directory.

## Phase 1 Limitations

Phase 1 generates and verifies website source
files only.

Tailwind CSS compilation, browser validation
and automatic website error correction will
be implemented in Phase 2.

Generated websites are not yet intended for
public execution or production deployment.