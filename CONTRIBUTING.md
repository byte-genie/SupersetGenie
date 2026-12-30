<!--
SPDX-FileCopyrightText: Copyright 2026 ByteGenie
SPDX-License-Identifier: Apache-2.0
-->

# Contributing to SupersetGenie

Thank you for your interest in contributing to **SupersetGenie**! We welcome bug fixes, SQL dialect improvements, SQL Lab UX enhancements, dashboard/chart presets, tests, and documentation updates.

Please report security vulnerabilities privately via [SECURITY.md](SECURITY.md) rather than opening a public issue.

## Before You Start

- **Bug reports:** Search [existing issues](https://github.com/byte-genie/SupersetGenie/issues) first, then open an issue with clear reproduction steps, Apache Superset version, and database dialect (`PostgreSQL`, `MySQL`, or `SQLite`).
- **Larger features or API changes:** Open an issue or [Discussion](https://github.com/byte-genie/SupersetGenie/discussions) to align on the design before submitting a large pull request.

## Local Development Setup

Prerequisites:
- **Python 3.12+**
- **Node.js 22+** with `npm`
- **Docker** with Docker Compose v2

Install development dependencies:

```bash
pip install -r requirements-dev.txt
npm --prefix frontend ci
```

To run the full local stack (PostgreSQL 16 + Apache Superset 6.1 + bundled `dynamics-zoho-hrstop` starter warehouse), follow the [Quickstart in README.md](README.md#quickstart):

```bash
docker compose up -d --build
```

## Quality Checks Before Opening a Pull Request

Run the same checks enforced by CI (`.github/workflows/ci.yml`) locally before pushing:

- **Backend unit tests:**
  ```bash
  pytest -q backend
  ```
- **Frontend typecheck:**
  ```bash
  npm --prefix frontend run typecheck
  ```
- **Extension bundle (`.supx`):**
  ```bash
  superset-extensions bundle
  ```
- **End-to-end SQL Lab sidebar check (optional, requires running Docker Compose stack):**
  ```bash
  docker compose exec -T superset cat /app/superset_home/admin_password | python dev/check_sidebar.py
  ```

## Pull Request Process

1. Create a feature branch from `main` (e.g., `git checkout -b feat/my-change`).
2. Keep pull requests focused and include unit tests for behavioral changes.
3. Open a pull request against `main` — `unit-and-bundle` and `compose-e2e` CI checks must pass, and maintainer review is required before merge.

By submitting a pull request to SupersetGenie, you agree that your contributions are licensed under the [Apache License 2.0](LICENSE).
