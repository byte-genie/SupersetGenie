<!--
SPDX-FileCopyrightText: Copyright 2026 ByteGenie
SPDX-License-Identifier: Apache-2.0
-->

# Security Policy

ByteGenie takes the security of **SupersetGenie**, your Apache Superset deployment, and your connected databases seriously.

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues, discussions, or pull requests.**

Report suspected vulnerabilities privately through either channel:

1. **GitHub Private Vulnerability Reporting (Preferred):**  
   Open a private advisory at [github.com/byte-genie/SupersetGenie/security/advisories/new](https://github.com/byte-genie/SupersetGenie/security/advisories/new).
2. **Email:**  
   Send details to **info@byte-genie.com** with the subject line `[Security] SupersetGenie`.

Please include:
- Affected component (`backend`, `frontend`, `sqlglot` AST validation, RBAC/RLS enforcement, or Docker/deployment config) and version/commit SHA.
- Clear steps or proof-of-concept to reproduce the issue.
- Assessment of potential impact (RBAC/RLS bypass, SQL injection or read-only AST bypass, CSRF, credential exposure, etc.).

We review all reports promptly and coordinate disclosure once a fix is available.
