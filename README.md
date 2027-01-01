<div align="center" id="top">
  <img src="./frontend/src/ByteGenie_logo_lamp.png" height="64" alt="ByteGenie logo" />

  <h1>SupersetGenie</h1>

  <h3>Neuro-Symbolic AI for Apache Superset — Natural Language to Verified SQL &amp; Native Dashboards</h3>

  <p>
    Ask business questions in plain English right inside <strong>Apache Superset 6.1 SQL Lab</strong>.<br/>
    <strong>ByteGenie's Neuro-Symbolic AI</strong> compiles governed, repeatable SQL from your semantic model, while Superset enforces RBAC, adapts the SQL dialect, executes queries locally on your warehouse, and builds native charts and dashboards in one click.
  </p>

  <p>
    <a href="#quickstart"><strong>Quickstart in 3 commands ↓</strong></a>
    &nbsp;·&nbsp;
    <a href="#why-neuro-symbolic-ai"><strong>Why Neuro-Symbolic AI?</strong></a>
    &nbsp;·&nbsp;
    <a href="#benchmarks"><strong>Benchmarks</strong></a>
    &nbsp;·&nbsp;
    <a href="#how-it-works"><strong>Product Tour</strong></a>
    &nbsp;·&nbsp;
    <a href="#architecture--security-boundary"><strong>Architecture</strong></a>
    &nbsp;·&nbsp;
    <a href="#installing-in-an-existing-superset-deployment"><strong>Production Install</strong></a>
    &nbsp;·&nbsp;
    <a href="#frequently-asked-questions-faq"><strong>FAQ</strong></a>
  </p>

  <p>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-blue.svg" alt="License: Apache 2.0" /></a>
    <a href="https://github.com/byte-genie/SupersetGenie/actions/workflows/ci.yml"><img src="https://github.com/byte-genie/SupersetGenie/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
    <img src="https://img.shields.io/badge/Apache_Superset-6.1-006b83" alt="Apache Superset 6.1" />
    <img src="https://img.shields.io/badge/Engine-ByteGenie_Neuro--Symbolic_AI-0a7ea4" alt="ByteGenie Neuro-Symbolic AI" />
    <img src="https://img.shields.io/badge/SQL-PostgreSQL_%7C_MySQL_%7C_SQLite-336791" alt="PostgreSQL | MySQL | SQLite" />
    <a href="#benchmarks"><img src="https://img.shields.io/badge/Enterprise_BI_Benchmark-95%25_Accuracy-00875a" alt="Enterprise BI Benchmark: 95% Accuracy" /></a>
  </p>

  <p>
    <a href="https://render.com/deploy?repo=https://github.com/byte-genie/SupersetGenie"><img src="https://render.com/images/deploy-to-render-button.svg" alt="Deploy to Render" height="32" /></a>
    &nbsp;&nbsp;
    <a href="https://codespaces.new/byte-genie/SupersetGenie?quickstart=1"><img src="https://github.com/codespaces/badge.svg" alt="Open in GitHub Codespaces" height="32" /></a>
    <br/>
    <sub>Deploy in 1 click on Render (no GitHub account required) or launch in GitHub Codespaces — zero local Docker install, zero signup</sub>
  </p>

  <img src="./docs/assets/sla-dashboard.png" width="100%" alt="Native Apache Superset dashboard with stacked bar chart, donut chart, conditional-formatted table, and filters generated from a natural-language prompt in SupersetGenie" />
  <p><em>A native multi-chart Superset dashboard with interactive filters generated from a single prompt in SQL Lab.</em></p>
</div>

---

## Why Neuro-Symbolic AI?

**SupersetGenie** is an open-source **Apache Superset AI extension** (`text-to-SQL` / `NL2SQL` and **Generative BI**) that brings semantic-model-grounded natural language querying and automated dashboard creation directly into **SQL Lab**.

Reliable analytics requires more than plausible-looking SQL — a revenue or SLA metric answered quickly is useless if a silent filter guess or bad join makes the number wrong. Instead of having a standalone LLM improvise raw SQL tokens from table names on every prompt, **SupersetGenie** pairs Apache Superset with **ByteGenie's Neuro-Symbolic AI** and a governed semantic model:

| Capability | Typical LLM Text-to-SQL | SupersetGenie (ByteGenie Neuro-Symbolic AI) |
| --- | --- | --- |
| **Metric & join accuracy** | Guesses joins and aggregations directly from column names; prone to `1:N` fan-out double-counting | Grounds every query in your semantic model's approved entities, relationships, and measures |
| **Ambiguity handling** | Makes silent assumptions buried inside generated SQL | Surfaces explicit **Review assumptions** on every query — or asks clarifying questions when assumptions are disabled |
| **Consistency** | Non-deterministic SQL across phrasing variations | Repeatable, governed metric definitions across SQL Lab queries, charts, and dashboards |
| **Warehouse data privacy** | Often streams row results or full schemas through chat middleware | **Zero warehouse row egress during queries** — Superset executes all SQL locally on your own database connection |
| **BI output** | Static chat charts or isolated SQL snippets | Native **Apache Superset** tabs, virtual datasets, charts, and editable dashboards |

### Enterprise-grade guardrails inside Superset

- **Read-only AST verification:** Every returned query is parsed and validated locally with `sqlglot` (rejecting DDL/DML, comments, templates, subqueries outside the approved AST, and unmapped tables or columns) before opening in SQL Lab.
- **Native Superset RBAC & RLS:** Enforces Superset dataset permissions, SQL Lab access, dialect transpilation (`PostgreSQL`, `MySQL`, `SQLite`), and `RLS_IN_SQLLAB` row-level security filters.
- **Server-side credential isolation:** ByteGenie API keys stay on the Superset server (`superset_config.py`) mapped per Superset user — never exposed to the browser.

---

## Benchmarks

Evaluated on the open [**Enterprise Cross-System BI Benchmark (`dynamics-zoho-hrstop`)**](https://github.com/byte-genie/semantic-modelling-benchmarks) — **100 multi-table analytical queries** spanning **3 SaaS schemas** (Microsoft Dynamics 365, Zoho CRM/Desk, and HRStop; **19 tables**, **37 governed KPI & financial rules**), including `1:N` fan-out chasm traps and multi-measure cross-system reconciliations. **Net Reliability** scores `+1` for each numerically correct answer, `0` for safe abstention/clarification, and `−1` for silent wrong answers (hallucinated SQL returning incorrect numbers):

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/benchmark-dark.png" />
    <img src="./docs/assets/benchmark-light.png" width="100%" alt="Enterprise Cross-System BI Benchmark comparing ByteGenie Neuro-Symbolic AI against Auto-Ontology and Codex Agentic Text-to-SQL on accuracy, net reliability, and query cost" />
  </picture>
</div>

| System / Arm | Accuracy (100 Qs) | Silent Wrong | Net Reliability | 100-Query Cost | Net Reliable / \$1 | Warehouse Row Probes / Query |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **ByteGenie (Small, v1.0)** | **95.0%** (95/100) | **5.0%** | **+90.0%** | **\$10.66** | **+8.44** | **0** |
| **ByteGenie (Medium, v1.0)** | **94.0%** (94/100) | 6.0% | **+88.0%** | \$24.44 | +3.60 | **0** |
| **ByteGenie (Nano, v1.0)** | 80.0% (80/100) | 20.0% | +60.0% | \$14.54 | +4.13 | **0** |
| **Auto-Ontology + Rules** *(Gemini 4 Neon)* | 30.0% (30/100) | 11.0% | +19.0% | \$43.99 | +0.43 | 10.4 |
| **Auto-Ontology Native** *(Gemini 4 Neon)* | 2.0% (2/100) | 28.0% | −26.0% | \$33.33 | −0.78 | 9.7 |
| **Codex Agentic** *(GPT-6.3 Astra (medium reasoning) + Model + SQL)* | 36.0% (36/100) | 64.0% | −28.0% | \$13.59 | −2.06 | 1.8 |

> Explore the interactive benchmark breakdown and Net Reliability methodology at **[byte-genie.com/benchmarks](https://www.byte-genie.com/benchmarks/)**.

---

## Quickstart

### Option A — 1-click cloud deploy on Render (no GitHub account or local Docker required)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/byte-genie/SupersetGenie)

Uses [render.yaml](render.yaml) to provision Apache Superset 6.1 (`ghcr.io/byte-genie/superset-genie:latest`) + two managed PostgreSQL 16 databases (Superset metadata + the 20-table `dynamics-zoho-hrstop` starter warehouse) at your own HTTPS URL. Render prompts you to choose your `SUPERSET_ADMIN_PASSWORD` during setup; sign in as `admin`, open **SQL → SQL Lab**, and open the **ByteGenie** sidebar.

### Option B — 1-click in GitHub Codespaces (browser IDE, zero local Docker)

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/byte-genie/SupersetGenie?quickstart=1)

Starts PostgreSQL 16 + Apache Superset 6.1 preloaded with the 20-table `dynamics-zoho-hrstop` starter warehouse and a scoped public demo key — no local install or ByteGenie signup required. Once the container finishes booting, the terminal prints your **URL**, **`admin`** username, and generated **password**, and port `8088` opens automatically.

### Option C — Local Docker Compose

Only **Docker Compose** is required to try the starter warehouse locally — [compose.yaml](compose.yaml) includes a zero-signup, rate-limited demo key scoped to the bundled 20-table synthetic ERP/CRM/HR warehouse (`dynamics-zoho-hrstop`). The multi-stage [Dockerfile](Dockerfile) compiles the TypeScript frontend, bundles the `.supx` extension, and starts **PostgreSQL 16 + Apache Superset 6.1** automatically.

**1. Build and start PostgreSQL + Superset**

```sh
docker compose up -d --build
```

**2. Sign in and open SQL Lab**

```sh
docker compose exec superset cat /app/superset_home/admin_password
```

Open **http://localhost:8088**, sign in as `admin`, navigate to **SQL → SQL Lab**, and open the **ByteGenie** panel in the right sidebar.

**3. *(Optional)* Add your own ByteGenie API key for custom semantic models**

To build semantic models from your own Superset databases, get a free key at [byte-genie.com](https://www.byte-genie.com/#get-api-key), set it in `.env`, and recreate the container:

```sh
cp .env.example .env
# Edit .env and set BYTEGENIE_API_KEY=<your-key>
docker compose up -d --force-recreate superset
```

### Try two starter prompts out of the box

Select the preloaded **`dynamics-zoho-hrstop`** semantic model *(all records are synthetic and unaffiliated with Microsoft, Zoho, or HRStop)*:

| Workflow | Prompt to paste | What happens |
| --- | --- | --- |
| **Verified SQL in SQL Lab** | **Question:** *"For active accounts not on credit hold, show active contract count, total annual contract value, and monthly net margin by industry and SLA tier."* | Compiles verified PostgreSQL, opens a dedicated SQL Lab tab, runs locally on `dynamics-zoho-hrstop`, and lists every assumption for review. |
| **One-click Native Dashboard** | **Question:** *"Across Dynamics contracts and Zoho service tickets, show breached SLA ticket counts, average resolution age, and total annual contract value at risk by SLA tier and country."*<br/>**Visualization Instructions:** *"Create a dashboard with a stacked bar chart by SLA tier and country, a donut chart by SLA tier, a summary table, and filters for SLA tier and country."* | Executes the primary query in SQL Lab, saves governed virtual datasets, builds native Superset charts + interactive filters, and opens the draft dashboard in a new tab (`Open … ↗`). |

> [!TIP]
> Set `SUPERSET_PORT` in `.env` to bind a host port other than `8088`. Stop the stack with `docker compose down`, or rebuild after local edits with `docker compose up -d --build superset`.

---

## How It Works

### 1. Ask in plain English & inspect every assumption

Type a business question and press **Generate SQL** (`Cmd/Ctrl + Enter`). ByteGenie returns a SQL plan against your semantic model; SupersetGenie verifies every referenced table and column against your permitted Superset datasets, opens the dialect-adapted SQL in a new SQL Lab tab, and keeps **Review assumptions** and **How ByteGenie interpreted your question** neatly tucked into expandable cards below your run controls.

<p align="center">
  <img src="./docs/assets/sqllab-query.png" width="100%" alt="SQL Lab running a verified multi-table PostgreSQL query generated by ByteGenie with Review assumptions expanded in the sidebar" />
</p>

```text
Question:     For active accounts not on credit hold, show active contract count,
              total annual contract value, and monthly net margin by industry and SLA tier.

Assumptions:  • Active accounts: dynamics_accounts.statecode = 'Active' AND creditonhold = FALSE
              • Active contracts: dynamics_contracts.statecode = 'Active' (joined on accountid)
              • Monthly net margin: monthly_recognized_revenue - monthly_service_cost

Execution:    Validated via sqlglot → executed locally in Superset SQL Lab on PostgreSQL
```

Uncheck **Allow assumptions** whenever you want ByteGenie to pause and ask clarifying questions instead of inferring defaults.

---

### 2. Turn answers into native Superset charts & dashboards

Add optional **Visualization Instructions** before generating SQL to create native Superset assets alongside your query:

- **Supported chart types:** Line, area, bar, stacked bar, pie, donut, treemap, funnel, big-number KPI, and formatted table, plus native dashboard filter controls.
- **Editable & native:** Review or rename the proposed **Dashboard name**, click **Visualize data**, and click **Open … ↗** to launch the saved Superset dashboard in a new browser tab while keeping your SQL Lab session open.
- **Tamper-safe:** Manually editing the generated SQL in SQL Lab runs the ad-hoc query normally and automatically skips saving dashboard artifacts against modified SQL.

<p align="center">
  <img src="./docs/assets/accounts-contracts-dashboard.png" width="100%" alt="Active Accounts & Contracts Overview dashboard created directly from SupersetGenie" />
</p>

---

### 3. Build & inspect semantic models directly from Superset tables

Already have databases connected to Superset? Click **Build semantic model** in the sidebar to create a semantic model directly from your physical Superset datasets — no external setup required:

1. **Pick a Superset connection & tables:** Filter and select 1–50 physical tables from a single database, catalog, and schema (virtual SQL datasets and row-filtered datasets are automatically excluded).
2. **Add optional business rules:** Define domain terminology, KPI formulas, or active-record filters, then click **Create semantic model**. SupersetGenie extracts a bounded CSV sample (up to 5,000 rows/table, 25 MB cap) from Superset's SQLAlchemy connection and streams live **Discovery Progress Logs**.
3. **Inspect & query immediately:** Review discovered tables, primary keys, joins, and measures inline, click **Review in ByteGenie ↗** to inspect or refine the full entity-relationship graph in ByteGenie, or click **Use this model** to start querying right away.

<p align="center">
  <img src="./docs/assets/build-semantic-model.png" width="100%" alt="Building a semantic model directly from physical Superset tables in the SQL Lab sidebar" />
</p>

At any time, expand **Model summary** beneath the model selector to browse the active semantic model's tables, primary keys, relationships, and measures without leaving SQL Lab:

<p align="center">
  <img src="./docs/assets/model-summary.png" width="100%" alt="Collapsible Model summary displaying 20 tables, primary keys, and measures inside SQL Lab" />
</p>

---

## Architecture & Security Boundary

SupersetGenie ships as a standard Apache Superset 6.1 `.supx` extension (`frontend/` React sidebar + `backend/` Flask-AppBuilder REST API). Query execution stays inside your Superset environment:

```mermaid
flowchart LR
  subgraph superset["Your Apache Superset 6.1 Environment"]
    direction TB
    ui["SQL Lab Sidebar UI (React / TypeScript)"]
    ext["SupersetGenie API (.supx) - sqlglot AST + RBAC/RLS"]
    sqllab["Superset SQL Lab + Chart & Dashboard DAOs"]
  end

  db[("Your Data Warehouse (PostgreSQL, MySQL, SQLite)")]
  bg["ByteGenie Neuro-Symbolic AI API (Semantic Models & SQL Planning)"]

  ui -- "Question / Viz prompt (CSRF + session)" --> ext
  ext -- "Model ID + prompt (Server-side API key)" --> bg
  bg -- "SQL plan + assumptions + dashboard spec" --> ext
  ext -- "Dialect-adapted, AST-verified SQL" --> ui
  ui -- "Execute & save visuals" --> sqllab
  sqllab -- "Read-only SQL over authorized connection" --> db
  ext -. "Bounded CSV sample (only on Build semantic model)" .-> bg
```

| Layer | Responsibility | Data Boundary |
| --- | --- | --- |
| **SQL Lab Sidebar (`frontend/`)** | Model selector, **Model summary**, **Build semantic model**, live progress logs (`sessionStorage`-persisted), and visualization links | Browser session + Superset CSRF protection; never sees `BYTEGENIE_API_KEY` |
| **Extension Backend (`backend/`)** | Enforces `ByteGenie` (`can_read` / `can_write`) & `Dataset` permissions, validates AST via `sqlglot`, transpiles SQL dialects, and creates charts/dashboards transactionally | Rejects unauthorized tables/columns, unsafe SQL constructs, and row-filtered virtual dataset exports |
| **Superset SQLAlchemy Engine** | Executes generated SQL in SQL Lab and powers saved charts and dashboards | **Warehouse rows stay between your database and Superset** during query execution |
| **ByteGenie Neuro-Symbolic AI API** | Hosts semantic models, discovers keys/relationships/measures during model builds, and compiles verified SQL plans | Receives questions + model IDs during querying; receives bounded table samples only when explicitly building a new model |

---

## Using Your Own Database

1. **Connect your database in Superset:** Add your PostgreSQL, MySQL, or SQLite connection under **Settings → Database Connections**, enable **Allow this database to be explored in SQL Lab**, and register physical datasets under **Data → Datasets**.
2. **Build or select a semantic model:** Open **SQL → SQL Lab**, click **Build semantic model** in the ByteGenie sidebar to discover a model directly from your Superset tables — or select an existing ByteGenie semantic model whose table and column names match your Superset datasets.
3. **Ask & visualize:** Generate verified SQL, run locally in SQL Lab, and create native Superset dashboards.

---

## Installing in an Existing Superset Deployment

1. **Build the `.supx` extension bundle** (or copy `/app/extension` from the `extension-builder` stage in [Dockerfile](Dockerfile)):

   ```sh
   npm --prefix frontend ci
   superset-extensions bundle
   ```

2. **Enable extensions and configure per-user ByteGenie keys** in `superset_config.py`:

   ```python
   FEATURE_FLAGS = {"ENABLE_EXTENSIONS": True}
   BYTEGENIE_API_URL = "https://api.byte-genie.com"
   # Optional custom ByteGenie web app URL for "Review in ByteGenie ↗" links:
   BYTEGENIE_APP_URL = "https://app.byte-genie.com"

   # Map Superset usernames to server-side ByteGenie API keys from your secret store:
   BYTEGENIE_API_KEYS = {
       "alice": os.environ["BYTEGENIE_KEY_ALICE"],
   }
   ```

3. **Assign Superset role permissions:**
   - Grant `can_read` on `ByteGenie` to let analysts list models, inspect model summaries, and generate SQL plans.
   - Grant `can_write` on `ByteGenie` (plus Superset permissions on `Dataset`, `Chart`, and `Dashboard`) to allow building new semantic models and saving charts/dashboards.

| Deployment Target | Example `BYTEGENIE_API_URL` |
| --- | --- |
| ByteGenie Cloud *(default)* | `https://api.byte-genie.com` |
| Local ByteGenie API *(from Docker Compose)* | `http://host.docker.internal:8080` |
| Self-managed ByteGenie API | `https://bytegenie.example.com` |

> [!NOTE]
> Supply the base URL **without** `/v1` (SupersetGenie appends `/v1/...` automatically). After editing `.env` in Docker Compose, run `docker compose up -d --force-recreate superset` to reload environment variables while keeping your Superset metadata volume intact.

---

## Development & Verification

Backend unit tests (`93` tests) run offline against a simulated HTTP transport. The Playwright browser suite ([dev/check_sidebar.py](dev/check_sidebar.py)) exercises model summaries, semantic model building, clarification prompts, assumptions/interpretation toggles, SQL Lab execution, and native dashboard creation without making billable API calls.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
npm --prefix frontend ci

# Unit tests & TypeScript check:
.venv/bin/pytest backend
npm --prefix frontend run typecheck

# End-to-end SQL Lab sidebar checks against a running Compose stack:
.venv/bin/pip install playwright
.venv/bin/playwright install chromium
docker compose exec -T superset cat /app/superset_home/admin_password | .venv/bin/python dev/check_sidebar.py
```

To run a live end-to-end dashboard smoke check against `dynamics-zoho-hrstop`:

```sh
docker compose exec -T superset cat /app/superset_home/admin_password | .venv/bin/python dev/check_dashboard.py
```

---

## Frequently Asked Questions (FAQ)

<details>
<summary><strong>How do I add AI text-to-SQL and natural-language dashboards to Apache Superset?</strong></summary>
<br/>
Install <strong>SupersetGenie</strong> as a native Apache Superset 6.1 <code>.supx</code> extension (or launch the included Docker Compose stack). It adds a <strong>ByteGenie</strong> assistant panel directly inside <strong>SQL Lab</strong> where analysts can generate verified SQL from plain English, inspect metric assumptions, execute queries locally, and save multi-chart Superset dashboards in one click.
</details>

<details>
<summary><strong>Does SupersetGenie send my warehouse rows to an external LLM when running queries?</strong></summary>
<br/>
<strong>No.</strong> During query execution, ByteGenie only receives your question and semantic model reference and returns a SQL plan. Superset validates the SQL AST locally with <code>sqlglot</code> and executes the query directly against your own database connection — row-level results stay inside Superset. (A bounded CSV sample of up to 5,000 rows/table is uploaded only when you explicitly click <strong>Build semantic model</strong> to discover a new semantic model from Superset tables.)
</details>

<details>
<summary><strong>How is ByteGenie Neuro-Symbolic AI different from standard LLM text-to-SQL tools?</strong></summary>
<br/>
Typical LLM text-to-SQL tools predict raw SQL tokens directly from table and column names, often producing inconsistent metrics, silent filter assumptions, or <code>1:N</code> join fan-out errors. <strong>ByteGenie Neuro-Symbolic AI</strong> combines natural-language understanding with symbolic guarantees over your governed semantic model — delivering repeatable metric definitions and explicitly listing every assumption for review (or asking clarifying questions when assumptions are turned off).
</details>

<details>
<summary><strong>Can I build a semantic model directly from databases already connected to Superset?</strong></summary>
<br/>
<strong>Yes.</strong> Click <strong>Build semantic model</strong> in the SQL Lab sidebar, select 1–50 physical Superset tables from a connection, optionally add business rules, and click <strong>Create semantic model</strong>. Once discovery completes, click <strong>Use this model</strong> to query it immediately or <strong>Review in ByteGenie ↗</strong> to inspect and refine the entity-relationship graph.
</details>

<details>
<summary><strong>Which Apache Superset versions and SQL databases are supported?</strong></summary>
<br/>
SupersetGenie targets <strong>Apache Superset 6.1+</strong> (with <code>ENABLE_EXTENSIONS = True</code>) and transpiles verified read-only SQL for <strong>PostgreSQL</strong>, <strong>MySQL</strong>, and <strong>SQLite</strong> connections exposed in SQL Lab.
</details>

<details>
<summary><strong>Does SupersetGenie enforce Superset RBAC permissions and Row-Level Security (RLS)?</strong></summary>
<br/>
<strong>Yes.</strong> Endpoints require Superset <code>ByteGenie</code> permissions (<code>can_read</code> for querying, <code>can_write</code> for building models and saving visuals), verify per-user access on every referenced physical Superset <code>Dataset</code>, and enforce <code>RLS_IN_SQLLAB</code> row-level security policies.
</details>

---

## Learn More

- **Product overview:** [Apache Superset Semantic Layer & Neuro-Symbolic Text-to-SQL](https://www.byte-genie.com/superset-semantic-layer/)
- **Interactive benchmarks:** [Enterprise BI, RuleArena & Causal Modelling Benchmarks](https://www.byte-genie.com/benchmarks/)
- **Architecture comparison:** [Apache Superset Semantic Layer Compared: Native vs. Cube/dbt vs. SupersetGenie](https://www.byte-genie.com/blog/superset-semantic-layer-comparison/)
- **Deep dive:** [Neuro-Symbolic AI vs. LLM Text-to-SQL: Why Enterprise BI Needs Net Reliability](https://www.byte-genie.com/blog/neuro-symbolic-ai-vs-llm-text-to-sql/)
- **Open source:** [ByteGenie Open Source Hub](https://www.byte-genie.com/open-source/)

---

## License

Licensed under the [Apache License 2.0](LICENSE).
