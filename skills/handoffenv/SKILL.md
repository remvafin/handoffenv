---
name: handoffenv
description: Audit environment variable documentation before deployment. Use when reviewing Python, JavaScript, TypeScript or Docker Compose projects, especially AI-generated apps.
---

# HandoffEnv

When preparing an application for deployment:

1. Identify the project root and its .env.example.
2. If uvx is installed, run:

   uvx --from git+https://github.com/remvafin/handoffenv@v0.1.0 handoffenv check . --format json

3. Report missing and duplicate variable names.
4. Suggest blank entries for missing keys in .env.example.
5. Never expose secret values or modify real .env files.
6. Ask permission before editing project files.
7. Explain that static analysis may miss dynamic references.

Do not claim the deployment is secure solely because
the scan passes.
