# DevAgent Lab

**An autonomous coding agent for building, evaluating, and refining responsive static websites.**

DevAgent Lab is a portfolio project that demonstrates how to turn an LLM into a goal-directed software engineering agent. Rather than returning code in a chat response, it plans a task, operates on real project files, builds the website, validates the result in a browser, attempts bounded corrections, and delivers an executable website.

The project focuses on the engineering of the **agent harness**: stateful orchestration, tool execution, context and token management, evaluation, failure handling, and cost-aware execution.

**Live demo:** [https://devagentlab.com](https://devagentlab.com)

## What DevAgent Lab can do

- Generate a static website from a natural-language instruction.
- Create and update project files using workspace-scoped tools.
- Compile Tailwind CSS locally and validate the result with Playwright.
- Detect technical issues and attempt corrections within configured limits.
- Apply follow-up instructions to an existing website, with backup and rollback handling.
- Preview the generated website in desktop and mobile views.
- Export the website as a ZIP archive that can run independently of the agent.
- Track job history, model calls, token consumption, estimated cost, and execution time.
- Preserve saved projects, workspaces, and reports across container recreation.

## Example workflow

1. Create a project named **Brew House Coffee**.
2. Enter a website generation instruction:

   > Create a modern, responsive coffee shop website with a warm color palette, coffee menu, about section and contact information.

3. Start generation and observe agent activity, evaluation, and usage information.
4. Load the website preview.
5. Request a follow-up change:

   > Change the website color palette to navy blue and cream. Update the hero heading to "Your Daily Moment of Coffee". Preserve all existing sections, functionality and responsive layouts.

6. Inspect the updated preview and download the ZIP archive.

The output is a static website built with HTML, Tailwind CSS, and JavaScript. It does not require a generated database or backend.

## Agent harness architecture

```mermaid
flowchart TD
    A["User instruction"] --> B["Initialize task and workspace"]
    B --> C{"Task type"}
    C -->|Generation| D["Plan website"]
    D --> E["Coding agent"]
    E -->|Tool calls| F["Execute workspace tools"]
    F --> E
    E -->|Ready for validation| G["Build and evaluate"]
    G --> H{"Evaluation result"}
    H -->|Pass| K["Finalize successful task"]
    H -->|Correctable failure| I["Bounded correction and re-evaluation"]
    I -->|Pass| K
    H -->|Non-correctable failure| L["Finalize failure"]
    I -->|Unresolved failure| L
    C -->|Modification| M["Backup, modify and evaluate"]
    M -->|Pass| K
    M -->|Rejected change| R["Restore backup when possible"]
    R --> L
    K --> N["Persist usage report and task result"]
    L --> N
    N --> O["Update job and project state"]
```

The LangGraph workflow coordinates the stages. Expected success and failure paths produce a final task result; iteration limits, execution limits, and task-level usage budgets bound the agent's work. Correction and modification contain their own evaluation and recovery logic.

### Key engineering decisions

| Component | Responsibility |
| --- | --- |
| Task and workspace managers | Manage task lifecycle and project-specific filesystem boundaries. |
| Task planner | Convert a user's instruction into an implementation plan. |
| Coding agent and tool manager | Translate model decisions into controlled file operations and return tool results to the agent. |
| Context and token management | Prepare model context, account for tokens, and constrain input and output size. |
| LangGraph runtime | Coordinate state, agent/tool loops, and conditional execution paths. |
| Execution manager | Run the local build process and publish compiled CSS. |
| Browser manager | Use Playwright and Chromium for desktop and mobile validation. |
| Evaluation manager | Score source completeness, build correctness, browser functionality, and responsive layout. |
| Correction manager | Use evaluation feedback to attempt targeted repairs within limits. |
| Modification manager | Modify an existing workspace, evaluate changes, and restore a backup if the change is rejected and rollback succeeds. |
| Usage manager | Track model calls, token usage, estimated cost, and budget decisions across a task. |
| Background task manager | Run jobs outside the HTTP request lifecycle and expose job progress and results. |
| Preview service | Serve generated files on a separate origin using signed, short-lived preview tickets. |

### Evaluation and recovery

The technical evaluation is part of the execution workflow, not just an optional preview. The evaluator checks required source files, CSS compilation, browser functionality, and responsive layout. A generation task must pass evaluation before it is treated as successful.

When an issue is classified as correctable, the correction manager may attempt a repair and re-evaluate the website. Environmental failures and unresolved issues are surfaced as failures instead of being reported as successful generations.

Follow-up modifications reuse the existing project workspace. They are evaluated before being accepted; backup and rollback handling helps preserve the last version when a modification fails. A restored website does not turn a failed modification into a successful job.

### Token and cost management

Usage is tracked at the task level, including the model calls involved in planning, coding, modification, and correction. Automatic correction within a task shares the same cumulative budget rather than receiving a new spending allowance each time it runs.

The usage manager checks configured limits before authorizing model calls and records actual token consumption returned by the model provider. Costs are estimates derived from configured input and output prices, not billing invoices. Those prices must be maintained for the selected model.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Agent orchestration | Python, LangGraph, LangChain, OpenAI API |
| API and validation | FastAPI, Pydantic, Uvicorn |
| User interface | React, Vite, Tailwind CSS |
| Generated websites | HTML, Tailwind CSS, JavaScript |
| Website build and browser testing | Node.js, npm, Tailwind CLI, Playwright, Chromium |
| Storage | Filesystem-backed project and job records, workspaces, evaluation and usage reports |
| Deployment | Docker, Docker Compose, Nginx, AWS EC2, Let's Encrypt |

## Production deployment

```mermaid
flowchart TD
    U["Browser / HTTPS"] --> N["Nginx reverse proxy on AWS EC2"]
    N -->|devagentlab.com| F["React frontend container"]
    N -->|devagentlab.com/api| B["FastAPI backend container"]
    N -->|preview.devagentlab.com| P["Separate preview container"]
    B --> A["LangGraph agent runtime"]
    A --> O["OpenAI API"]
    A --> T["Tailwind build + Playwright evaluation"]
    A --> W[("Named Docker volumes")]
    B --> W
    P -->|Read-only workspace and project data| W
    F -.->|Authenticated API and embedded preview| N
```

The live application is deployed on an AWS EC2 instance in Singapore using a Docker Compose stack. Host Nginx terminates HTTPS and routes the frontend, API, and preview traffic. Container application ports bind to localhost and persistent Docker volumes separate stored data from the container lifecycle.

### Security and reliability controls

- Authenticated application endpoints, CSRF protection for state-changing requests, and secure HTTP-only session cookies in the HTTPS deployment.
- Separate preview origin, expiring signed preview tickets, and a sandboxed preview iframe.
- Non-root backend execution, workspace-scoped file tools, and a Chromium-compatible seccomp profile with browser sandboxing enabled.
- Read-only workspace and project data mounts for the preview service.
- Configurable iteration, execution, and task-level token and estimated-cost limits.
- Persistent project metadata, workspaces, job history, and reports.
- Credentials and signing secrets are supplied through ignored environment files, rather than committed to source control.

These controls are intended for a limited-scope demonstration, not as a guarantee of isolation for arbitrary untrusted workloads.

## Repository structure

The primary components are organized as follows:

```text
app/
  agents/                Planning and coding agents
  core/                  Configuration, state schemas and exceptions
  managers/              Workspace, tools, build, evaluation and usage management
  runtime/               LangGraph orchestration
  api/                   FastAPI, authentication and background jobs
  preview/               Separate preview service
build_environment/       Local Tailwind build dependencies
frontend/                React application
tests/                   Automated tests
deploy/
  docker/                Browser seccomp profile
  nginx/                 Reverse proxy configuration template
Dockerfile                Backend/preview image definition
docker-compose.yml        Local container configuration
docker-compose.production.yml
.env.example
.env.production.example
```

## Getting started locally

### Prerequisites

- Git
- Docker Engine or Docker Desktop with Docker Compose
- An OpenAI API key with access to the configured model
- Available host ports 8000, 8002, and 8080

Clone the repository:

```bash
git clone https://github.com/willianlay07/devagentlab.git
cd devagentlab
cp .env.example .env
```

If the repository is still private, cloning requires authorized GitHub access.

### Configuration

Edit the local `.env` file using the supplied template. Configure at least:

| Setting | Purpose |
| --- | --- |
| `OPENAI_API_KEY` | Model provider credential |
| `OPENAI_MODEL` | Model used by the agent |
| `API_ADMIN_USERNAME` | Local admin username |
| `API_ADMIN_PASSWORD_HASH` | Argon2 password hash, not a plaintext password |
| `API_PREVIEW_SIGNING_SECRET` | Independent random preview-signing secret |
| `USAGE_MAX_TASK_TOKENS` | Cumulative token allowance per task |
| `USAGE_MAX_TASK_COST_USD` | Estimated cost allowance per task |
| `USAGE_INPUT_PRICE_PER_MILLION` | Configured model input-token price |
| `USAGE_OUTPUT_PRICE_PER_MILLION` | Configured model output-token price |
| `USAGE_ENFORCE_COST_LIMIT` | Enables estimated-cost enforcement |

Set both model prices to appropriate positive values when cost enforcement is enabled. Use the pricing applicable to the configured model rather than treating template values as current provider prices.

Generate a random signing secret, for example with `openssl rand -hex 32`, and put it in the local environment file. Never commit actual credentials. Use a different signing secret for each deployment.

Build the backend image:

```bash
docker compose build backend
```

Generate a local admin password hash using the dependencies installed in that image:

```bash
docker compose run --rm --no-deps --entrypoint python backend \
  -c 'from getpass import getpass; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(getpass("Admin password: ")))'
```

Set `API_ADMIN_PASSWORD_HASH` in `.env` to the generated hash, enclosed in single quotes so the dollar signs in the hash are preserved. Use your chosen local credentials at login, rather than assuming the demo's pre-filled values match your configuration.

### Start the application

```bash
docker compose build frontend
docker compose up -d --no-build --pull never
docker compose ps
```

Open the frontend at [http://127.0.0.1:8080](http://127.0.0.1:8080).

The backend is available locally on port 8000 and the preview service uses host port 8002. If you change host ports or origins, update the relevant Compose and frontend build settings together.

To inspect backend logs:

```bash
docker compose logs -f backend
```

To stop the application without deleting named volumes:

```bash
docker compose down
```

Do not use `docker compose down -v` unless you intentionally want to remove saved projects and other persistent data.

For an HTTPS deployment, use the production environment template, the production Compose override, and your own reverse proxy, domains, and TLS certificates.

## Testing and verified behavior

The project was developed incrementally with automated tests for the agent components and LangGraph workflow. In a configured development environment, run the Python test suite from the repository root:

```bash
python -m pytest -q
```

Model-backed end-to-end jobs, unlike mocked unit tests, may incur provider charges.

The live deployment has also been manually verified for:

- Website generation and successful preview.
- Local CSS compilation and browser-based technical evaluation.
- Follow-up modification and independent ZIP export.
- Token and estimated-cost reporting.
- Authentication and invalid preview-ticket rejection.
- HTTPS connectivity and container port configuration.
- Project persistence after container recreation.
- Resource usage on the existing EC2 instance.

These checks demonstrate the exercised workflows; they do not constitute a penetration test, large-scale load test, or a guarantee of all generated website quality.

## Scope and limitations

DevAgent Lab deliberately focuses on static responsive websites, not general-purpose software repositories or full-stack application generation. It does not provision databases or build backend services for generated websites.

The live portfolio demo uses a shared admin account and filesystem-backed persistence. It is intended for controlled demonstrations rather than multi-tenant production use. Jobs and sessions are managed within the application process; saved projects and reports persist, but in-flight jobs are not guaranteed to resume after process interruption.

Token and estimated-cost budgets apply per task, not across all demo visitors or all tasks. Technical evaluation can detect a defined set of issues but cannot prove that a website satisfies every user requirement, is visually ideal, or is safe for arbitrary production use. Generated output should be reviewed before deployment.

## Author

**Wai Hlyan Hein**

Senior web application developer focused on applied AI engineering, autonomous agents, and agent harness design.

- GitHub: [willianlay07](https://github.com/willianlay07)
- Live project: [DevAgent Lab](https://devagentlab.com)
