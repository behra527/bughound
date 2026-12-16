# BugHound AI-Powered Autonomous Bug Investigation & Resolution Platform

**An intelligent multi-agent software engineering platform that investigates bugs, validates root causes, generates constrained code patches, and automates pull-request creation with human approval and isolated CI verification.**

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/React-Frontend-61DAFB?logo=react&logoColor=black" />
  <img src="https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white" />
  <img src="https://img.shields.io/badge/AI-Multi--Agent-8A2BE2" />
  <img src="https://img.shields.io/badge/GitHub-API-181717?logo=github&logoColor=white" />
  <img src="https://img.shields.io/badge/Deployment-Human--Approved-orange" />
</p>

---

## Overview

BugHound is an AI-powered bug investigation and resolution platform designed to streamline the software debugging lifecycle.

Traditional bug management systems primarily track issues and coordinate manual debugging. BugHound extends this workflow through a structured multi-agent architecture that investigates real repository evidence, independently validates suspected root causes, generates constrained code patches, and dispatches tests to an external CI runner.

The platform combines Large Language Models (LLMs), GitHub's HTTPS API, PostgreSQL-backed workflow orchestration, and human-in-the-loop approval to provide a controlled approach to AI-assisted software maintenance.

Instead of allowing autonomous agents unrestricted access to source code execution or production branches, BugHound enforces explicit authorization, evidence-based processing, isolated test execution, and administrator-controlled pull-request creation.

### Core Capabilities

- **AI-powered bug investigation:** Analyze authorized GitHub repositories and identify potential sources of software defects.
- **Independent root cause validation:** Validate investigation findings before generating code changes.
- **Constrained patch generation:** Generate unified diffs limited to selected, evidence-backed existing source files.
- **External CI execution:** Dispatch patches to an independently configured isolated CI runner.
- **Human-in-the-loop approval:** Require administrator approval before writing changes to GitHub.
- **Automated pull-request creation:** Create dedicated fix branches, commit approved changes, and open pull requests.
- **Post-PR verification:** Verify the approved commit through actual external build and test execution.
- **Persistent workflow tracking:** Store tickets, agent executions, audit events, and execution results in PostgreSQL.

---

## System Architecture

BugHound uses a modular architecture consisting of a React frontend, FastAPI backend, PostgreSQL database, background worker, LLM provider, GitHub API integration, and an external CI runner.

### High-Level Architecture

```mermaid
flowchart TB
    subgraph CLIENT["Presentation Layer"]
        UI["React Application"]
        CUSTOMER["Customer Portal"]
        ADMIN["Admin Dashboard"]
        UI --> CUSTOMER
        UI --> ADMIN
    end

    subgraph BACKEND["Application Layer"]
        API["FastAPI REST API"]
        AUTH["JWT Authentication & RBAC"]
        TICKET["Ticket Management"]
        WORKER["Background Worker"]
        AGENTS["Multi-Agent Orchestrator"]
        API --> AUTH
        API --> TICKET
        TICKET --> WORKER
        WORKER --> AGENTS
    end

    subgraph DATA["Persistence Layer"]
        DB[("PostgreSQL")]
        RUNS["Agent Runs"]
        AUDIT["Audit Logs"]
        DB --> RUNS
        DB --> AUDIT
    end

    subgraph INTEGRATIONS["External Integrations"]
        LLM["OpenRouter / LLM"]
        GITHUB["GitHub HTTPS API"]
        CI["Isolated External CI Runner"]
    end

    UI <-->|HTTPS / JSON| API
    API <--> DB
    WORKER <--> DB
    AGENTS <--> LLM
    AGENTS <--> GITHUB
    AGENTS --> CI
    CI -->|Authenticated Callback| API
    API -->|Approved Changes Only| GITHUB
```

### Architectural Components

| Component | Responsibility |
|---|---|
| React | Customer and administrator interfaces |
| FastAPI | REST API, authentication, authorization, and business logic |
| PostgreSQL | Persistent tickets, workflow states, agent runs, and audit events |
| Background Worker | Claims queued tickets and coordinates agent execution |
| OpenRouter | Provides access to configured LLM models |
| GitHub HTTPS API | Reads authorized repository evidence and creates approved pull requests |
| External CI Runner | Executes patch tests and post-PR verification in an isolated environment |

---

## Multi-Agent Architecture

BugHound implements a four-stage agent pipeline with distinct responsibilities and validation boundaries.

### Agent Workflow

```mermaid
flowchart TD
    START["Administrator Assigns Authorized Repository"]
    START --> A1

    subgraph PIPELINE["AI Agent Pipeline"]
        A1["Agent 1: Repository Investigator"]
        A2["Agent 2: Root Cause Validator"]
        A3["Agent 3: Patch Generator"]
        A4["Agent 4: External Test Dispatcher"]

        A1 --> A2
        A2 -->|Validated| A3
        A2 -->|Not Validated| STOP["Stop: Root Cause Unverified"]
        A3 --> A4
        A4 -->|Tests Failed| RETRY["One Controlled Patch Retry"]
        RETRY --> A3
        A4 -->|Tests Passed| REVIEW["Awaiting Administrator Approval"]
    end

    REVIEW --> APPROVE{"Administrator Decision"}
    APPROVE -->|Reject| REJECTED["Rejected"]
    APPROVE -->|Approve| PR["Create Fix Branch and Pull Request"]
    PR --> VERIFY["External Post-PR Verification"]
    VERIFY -->|Passed| RESOLVED["Resolved"]
    VERIFY -->|Failed / Blocked| BLOCKED["Verification Failed / Blocked"]
```

### Agent Responsibilities

#### Agent 1 — Repository Investigator

Investigates the authorized GitHub repository using GitHub's HTTPS API.

Responsibilities:

- Retrieve repository metadata and default branch.
- Inspect recent commits and repository structure.
- Retrieve selected source files.
- Analyze bug descriptions and reproduction steps.
- Identify potentially problematic code paths.
- Produce an evidence-based investigation report.

**Output:** Investigation findings, repository evidence, assumptions, confidence, and suspected root cause.

#### Agent 2 — Root Cause Validator

Independently evaluates the investigation report and collected evidence.

Responsibilities:

- Assess the suspected root cause.
- Evaluate whether the evidence supports the investigation.
- Identify unsupported assumptions.
- Validate the proposed explanation.
- Stop processing when the root cause cannot be validated.

**Output:** Root cause validation report and validation status.

#### Agent 3 — Patch Generator

Generates constrained source-code modifications based on validated findings.

Responsibilities:

- Generate corrected contents for selected existing files.
- Restrict modifications to collected evidence.
- Reject unsafe paths, duplicate paths, and oversized files.
- Generate a unified diff.
- Preserve the original base commit for verification.

Constraints:

- Maximum three selected existing source files.
- Maximum 40 KB per file.
- No arbitrary file creation.
- No dependency modifications.
- No CI/CD workflow modifications.
- One controlled retry when external patch tests fail.

**Output:** Proposed file changes, unified diff, and patch SHA-256 digest.

#### Agent 4 — External Testing Dispatcher

Coordinates patch testing through a separately configured CI runner.

Responsibilities:

- Generate and persist a unique execution ID.
- Submit the patch and base commit information.
- Authenticate the runner request.
- Validate runner acceptance and execution callbacks.
- Verify execution status, exit code, commit SHA, and patch digest.
- Return verified test outcomes to the workflow.

**Output:** Actual CI execution report and testing status.

Agent 4 does not execute repository code on the FastAPI server or worker host.

---

## End-to-End Business Workflow

BugHound separates customer bug reporting from repository authorization and automated processing.

```mermaid
sequenceDiagram
    autonumber
    actor Customer
    actor Admin
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Worker
    participant Agents as AI Agents
    participant GH as GitHub API
    participant CI as External CI Runner

    Customer->>API: Submit bug report
    API->>DB: Save ticket (pending_admin)
    API-->>Customer: Ticket created

    Admin->>API: Assign authorized repository
    API->>DB: Save assignment and audit event
    API->>DB: Queue ticket

    Worker->>DB: Claim queued ticket
    Worker->>Agents: Start investigation

    Agents->>GH: Read repository evidence
    Agents->>Agents: Investigate and validate root cause
    Agents->>Agents: Generate constrained patch

    Agents->>CI: Dispatch patch tests
    CI-->>API: Authenticated execution callback

    API->>DB: Persist verified test results
    API-->>Admin: Patch awaiting approval

    alt Administrator approves
        Admin->>API: Approve patch
        API->>GH: Recheck base SHA and write authorization
        API->>GH: Create branch, commit, and PR
        API->>CI: Dispatch post-PR verification
        CI-->>API: Authenticated verification callback
        API->>DB: Resolve only after successful verification
    else Administrator rejects
        Admin->>API: Reject patch
        API->>DB: Persist rejection and audit event
    end
```

### Customer Workflow

1. Customer logs into the customer portal.
2. Customer submits a bug title, description, and reproduction steps.
3. The API creates a ticket in `pending_admin`.
4. The customer can track ticket status and review accessible agent results.
5. Customers cannot assign repositories or start agent processing.

### Administrator Workflow

1. Administrator reviews pending tickets.
2. Administrator assigns an explicitly authorized public GitHub repository.
3. The ticket enters the worker queue.
4. Administrator reviews investigation findings, validation results, proposed changes, and actual CI evidence.
5. Administrator approves or rejects the proposed patch.
6. Approved changes are committed to a dedicated branch and submitted through a pull request.
7. The ticket becomes resolved only after successful post-PR verification.

---

## Security Architecture

Security and authorization are fundamental design requirements.

BugHound follows a controlled execution model that avoids unrestricted repository access and arbitrary code execution on the application host.

### Security Controls

| Security Control | Implementation |
|---|---|
| Repository authorization | Explicit `AUTHORIZED_REPOSITORIES` allowlist |
| Repository validation | Canonical public GitHub HTTPS URLs only |
| Authentication | JWT-based authentication |
| Role authorization | Customer and administrator access control |
| Password protection | Password hashing and protected authentication |
| Repository access | GitHub HTTPS API; no repository cloning |
| Patch restrictions | Evidence-backed existing files and path validation |
| Code execution | External isolated CI runner only |
| Callback authentication | Dedicated runner callback secret |
| Transport security | HTTPS/TLS for external integrations |
| Change approval | Mandatory administrator approval |
| GitHub writes | Dedicated fix branch and pull request |
| Production protection | No direct default-branch writes |
| Auditability | Persisted audit events and agent execution records |

### Critical Safety Guarantees

- Customer submissions never automatically start agent processing.
- Public GitHub visibility does not imply repository authorization.
- The API and worker never clone repositories or execute repository code.
- No patch is written to GitHub without administrator approval.
- The original production/default branch is never modified directly.
- Automatic pull-request merging is disabled.
- Missing integrations create persisted blockers rather than simulated success.
- A ticket cannot become resolved without actual successful post-PR verification.

---

## Ticket Lifecycle and State Management

Ticket processing is persisted in PostgreSQL and follows explicit workflow states.

```mermaid
stateDiagram-v2
    [*] --> pending_admin
    pending_admin --> queued: Admin assigns repository
    queued --> queued_worker: Worker claims ticket
    queued_worker --> investigating
    investigating --> validating
    validating --> root_cause_unverified: Validation failed
    validating --> patching: Validation passed
    patching --> testing
    testing --> tests_failed: Runner reports failure
    tests_failed --> patching: One retry
    testing --> testing_blocked: Runner unavailable
    testing --> awaiting_approval: Tests passed
    awaiting_approval --> rejected: Admin rejects
    awaiting_approval --> verifying: Admin approves and PR created
    verifying --> resolved: Post-PR verification passed
    verifying --> verification_failed: Verification failed
    verifying --> verification_blocked: Verification unavailable
    awaiting_approval --> github_blocked: GitHub write blocked
```

### Principal Ticket States

| State | Description |
|---|---|
| `pending_admin` | New customer submission awaiting administrator review |
| `queued` | Repository assigned and work queued |
| `queued_worker` | Worker has claimed the ticket |
| `investigating` | Repository investigation in progress |
| `validating` | Root cause validation in progress |
| `patching` | Patch generation in progress |
| `testing` | External patch testing in progress |
| `root_cause_unverified` | Root cause validation unsuccessful |
| `awaiting_approval` | Actual patch tests passed |
| `tests_failed` | Patch testing failed |
| `testing_blocked` | Testing could not be configured or dispatched |
| `rejected` | Administrator rejected the proposed patch |
| `verifying` | Approved PR undergoing final verification |
| `github_blocked` | GitHub write operation blocked |
| `verification_blocked` | Post-PR verification unavailable |
| `verification_failed` | Post-PR verification failed |
| `resolved` | Approved commit successfully verified |

Agent execution records and audit events are persisted for traceability.

---

## External CI Runner Integration

The CI runner is a separately deployed service and is intentionally not included as an unsafe local code executor.

### Patch Testing

The backend dispatches an authenticated JSON POST containing:

- `ticket_id`
- `run_id`
- `phase`
- Repository URL
- Base branch and commit SHA
- Fix branch
- Unified patch
- Patch SHA-256
- Callback URL

The runner must acknowledge the request with HTTP `200` or `202` and return the same `run_id`.

### Execution Callback

After execution, the runner submits its results to the callback endpoint using:

`X-Runner-Secret: RUNNER_CALLBACK_SECRET`

Required callback fields:

- `phase`
- `run_id`
- `status`
- `executed`
- `exit_code`
- `run_url`
- `summary`
- `logs`

Patch testing must also include the exact `base_commit_sha` and `patch_sha256`.

Post-PR verification must include:

- `tested_commit_sha`
- Actual build status
- Actual test status
- Deployment status
- Health-check status

Deployment and health-check statuses must explicitly report `passed` or `not_configured`.

A successful result requires actual execution, exit code zero, matching execution identifiers, and valid verification evidence.

The runner must provide disposable execution environments, resource limits, network controls, TLS, and authenticated callbacks.

---

## Technology Stack

### Backend

- Python 3.14
- FastAPI
- SQLAlchemy
- Alembic
- PostgreSQL
- Pydantic
- JWT authentication
- Background worker architecture

### Frontend

- React
- JavaScript / TypeScript, depending on the existing frontend implementation
- REST API integration

### AI and LLM Infrastructure

- OpenRouter API
- Configurable LLM models
- Multi-agent orchestration
- Evidence-based root cause analysis
- Constrained patch generation

### External Integrations

- GitHub HTTPS REST API
- External isolated CI runner
- Authenticated asynchronous callbacks

### Development Infrastructure

- Python virtual environments
- PostgreSQL
- Alembic database migrations
- Uvicorn
- Pytest

**Infrastructure note:** BugHound does not require or use Docker or Docker Compose. PostgreSQL and the CI runner are provisioned separately.

---

## Project Structure

The backend follows a modular application architecture.

```text
BugHound/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── worker.py
│   │   ├── bootstrap_admin.py
│   │   │
│   │   ├── agents/
│   │   │   ├── investigator.py
│   │   │   ├── validator.py
│   │   │   ├── patch_generator.py
│   │   │   └── test_dispatcher.py
│   │   │
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── integrations/
│   │
│   ├── alembic/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   └── React application
│
├── .gitignore
└── README.md
```

*Note: This is a logical representation of the architecture. Adjust directory names to match the actual repository.*

---

## API Overview

All endpoints are prefixed with `/api`.

| Method | Endpoint | Access |
|---|---|---|
| POST | `/auth/login` | Public |
| GET | `/auth/me` | Customer / Admin |
| PATCH | `/auth/profile` | Customer / Admin |
| POST | `/auth/change-password` | Customer / Admin |
| POST | `/admin/customers` | Admin |
| GET | `/admin/customers` | Admin |
| POST | `/tickets` | Customer |
| GET | `/tickets` | Customer / Admin |
| GET | `/tickets/{id}` | Customer / Admin |
| GET | `/tickets/{id}/agents` | Customer / Admin |
| GET | `/tickets/{id}/repository` | Customer / Admin |
| POST | `/admin/tickets/{id}/repository` | Admin |
| POST | `/admin/tickets/{id}/approve` | Admin |
| POST | `/admin/tickets/{id}/reject` | Admin |
| GET | `/admin/integrations` | Admin |
| GET | `/admin/audit` | Admin |
| POST | `/runner/tickets/{id}/result` | CI Runner |

Interactive API documentation is available through FastAPI Swagger UI.

---

## Installation and Local Development

### Prerequisites

- Python 3.14
- Node.js and npm
- PostgreSQL
- OpenRouter API credentials
- GitHub token with the required repository permissions
- Separately configured CI runner for real testing and verification

### 1. Clone the repository

```powershell
git clone https://github.com/YOUR_USERNAME/BugHound.git

cd BugHound
```

### 2. Create the Python environment

```powershell
py -3.14 -m venv backend\.venv

backend\.venv\Scripts\Activate.ps1

python -m pip install -r backend\requirements.txt
```

### 3. Configure environment variables

```powershell
Copy-Item backend\.env.example backend\.env
```

Configure the following values in `backend/.env`:

```env
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/bughound

JWT_SECRET=YOUR_HIGH_ENTROPY_JWT_SECRET

ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=YOUR_SECURE_ADMIN_PASSWORD

AUTHORIZED_REPOSITORIES=owner/repository

OPENROUTER_API_KEY=YOUR_OPENROUTER_API_KEY
OPENROUTER_MODEL=YOUR_CONFIGURED_MODEL

GITHUB_TOKEN=YOUR_GITHUB_TOKEN

CI_RUNNER_URL=https://your-runner.example.com
CI_RUNNER_TOKEN=YOUR_RUNNER_TOKEN
RUNNER_CALLBACK_SECRET=YOUR_CALLBACK_SECRET

PUBLIC_API_URL=https://your-api.example.com

CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Use unique, high-entropy secrets. Never commit `.env` or expose backend credentials to the React frontend.

### 4. Run database migrations

Create the PostgreSQL database using your approved PostgreSQL installation.

```powershell
Set-Location backend

python -m alembic upgrade head
```

### 5. Create the administrator account

```powershell
python -m app.bootstrap_admin
```

### 6. Start the FastAPI server

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 7. Start the background worker

Open a second terminal:

```powershell
Set-Location backend

python -m app.worker
```

Configure OpenRouter and the authorized repositories before starting the worker.

### 8. Start the React frontend

Open another terminal from the project root:

```powershell
npm install

npm run dev
```

### Local Development URLs

| Service | URL |
|---|---|
| React Frontend | http://localhost:5173 |
| FastAPI Backend | http://localhost:8000 |
| Swagger Documentation | http://localhost:8000/docs |
| Liveness | http://localhost:8000/health/live |
| Readiness | http://localhost:8000/health/ready |

### Run Backend Tests

From the backend directory:

```powershell
python -m pytest
```

---

## Configuration and Integration Requirements

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection |
| `JWT_SECRET` | JWT signing secret |
| `ADMIN_EMAIL` | Initial administrator email |
| `ADMIN_PASSWORD` | Initial administrator password |
| `AUTHORIZED_REPOSITORIES` | Explicit repository allowlist |
| `OPENROUTER_API_KEY` | LLM provider authentication |
| `OPENROUTER_MODEL` | Configured LLM model |
| `GITHUB_TOKEN` | Authorized GitHub write operations |
| `CI_RUNNER_URL` | External runner endpoint |
| `CI_RUNNER_TOKEN` | Runner request authentication |
| `RUNNER_CALLBACK_SECRET` | Callback authentication |
| `PUBLIC_API_URL` | Runner-accessible callback base URL |
| `CORS_ORIGINS` | Allowed frontend origins |

Missing external integrations are reported as persisted workflow blockers. No agent execution, test result, pull request, deployment, or successful verification is fabricated.

---

## Engineering Principles

BugHound is designed around the following principles:

1. **Human-in-the-loop automation:** AI proposes changes; administrators authorize them.
2. **Evidence-driven reasoning:** Agent outputs must be grounded in actual repository evidence.
3. **Explicit authorization:** Repository access and modifications require allowlisted authorization.
4. **Separation of concerns:** API processing, background orchestration, and external code execution remain separate.
5. **Constrained modifications:** Generated patches are limited to selected existing source files.
6. **Execution isolation:** Untrusted repository code never executes on the application host.
7. **Persistent observability:** Workflow states, agent runs, and audit events are recorded.
8. **Fail-closed integration handling:** Missing services or invalid callbacks cannot produce false success.
9. **Protected production branches:** Changes are delivered through administrator-approved pull requests.
10. **Verified resolution:** A ticket is resolved only after actual post-PR build and test verification.

---

## Project Status

BugHound provides an end-to-end customer-to-administrator workflow, multi-agent investigation architecture, constrained patch generation, GitHub integration, and an external CI runner contract.

The actual availability of OpenRouter, GitHub write authorization, and external CI execution depends on environment-specific configuration.

The CI runner is a separate integration and is not bundled as a local repository-code execution service.

---

## License

Specify the license applicable to this repository before making the project publicly available.

---

## Author

**Muhammad Behram Hassan**

AI Engineer | AI/ML Solutions Architect | Generative AI Engineer

Interested in multi-agent systems, LLM applications, autonomous software engineering, and production-grade AI infrastructure.
