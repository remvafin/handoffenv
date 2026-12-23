# HandoffEnv

**The configuration handoff for AI-generated apps.**

Turn static configuration findings into a precise, reviewable handoff for your coding agent — without exposing secret values.

A local, dependency-free CLI for Python, JS/TS and Docker Compose projects.
When someone adds `process.env.DATABASE_URL` but forgets to update
`.env.example`, HandoffEnv shows exactly where the drift occurs.

```text
$ handoffenv check examples/broken
HandoffEnv: 3 referenced keys; 2 missing, 1 not found, 0 duplicates.
  MISSING DATABASE_URL — app.ts:3
  MISSING QUEUE_NAME — worker.py:3
  NOT FOUND OLD_API_KEY
```

## Connect your coding agent

Review the [Agent Skill](skills/handoffenv/SKILL.md) before installing it.

```sh
npx skills add remvafin/handoffenv --skill handoffenv
```

Requires a compatible coding agent and the skills CLI. To run the checker
directly from the published Git tag without registering a package:

```sh
uvx --from git+https://github.com/remvafin/handoffenv@v0.2.0 handoffenv audit .
```

Requires uv and network access for the initial download.

## A reviewable AI handoff

```sh
handoffenv audit examples/agent-handoff
handoffenv audit . --format json
handoffenv audit . --format markdown
```

The audit emits a versioned JSON schema, actionable finding codes, relative
source locations, counts separated into documentation blockers and review
items, and blank template additions. It also checks potentially sensitive names
with Next.js/Vite public prefixes and lists tracked .env file paths when the
scan root is the Git repository root. It never reads actual .env files during
normal auditing, never writes a fix, and never outputs assignment values.
Use a coding agent to review and apply the suggested blank additions with your
approval, then run the audit again.

A public-prefix finding is a **heuristic** about a name, not confirmation of
a real leak. A tracked env file can be legitimate test configuration. A
no-findings status means only that supported checks found nothing; it does
not verify credentials, deployment settings, connectivity or runtime security.

The audit returns 1 for documentation blockers, or review findings in
strict mode. Its JSON output is intended for automation and agent handoffs.

## Try it locally

Python 3.10+ required. No runtime dependencies.

From a checkout of this repository:

```sh
python -m pip install .
handoffenv check examples/broken
handoffenv check .
```

The first check intentionally returns a nonzero exit code. To try without
installing, run `PYTHONPATH=src python -m handoffenv check examples/broken`
on macOS/Linux.

## Fix the handoff

```sh
handoffenv template .
handoffenv check . --format json
handoffenv check . --strict --exclude 'tests/*' --ignore 'VITE_*'
```

`template` prints blank assignments to standard output; review and merge
them into your existing .env.example. It never writes a file automatically.

`check` compares supported source references with the assignment names in
.env.example. Missing and duplicate declarations fail the check. Names in the
template not observed by the scanner are warnings by default; they may be
needed by deployment tooling. Strict mode also fails on unused keys or scan
warnings.

| Exit | Meaning |
| --- | --- |
| 0 | Check passed |
| 1 | Missing or duplicate keys (or unused keys in strict mode) |
| 2 | Invalid input, missing template, or incomplete strict scan without findings |

## Supported patterns

- Python: literal calls to `os.getenv`, `os.environ.get` and
  `os.environ.setdefault`; subscript reads; common aliases imported from os.
- JS/TS: `process.env.KEY`, `process.env['KEY']`, `import.meta.env.KEY`,
  literal `Deno.env.get('KEY')`.
- Docker Compose: common dollar-brace variable interpolation in standard
  Compose filenames.

Common runtime-provided keys (NODE_ENV, MODE, DEV, PROD, SSR, BASE_URL) are
ignored by default; use `--include-builtins` to check them. Use `--ignore`
and `--exclude` repeatedly for project-specific exceptions.

## CI

After installing HandoffEnv in the CI environment, add:

```yaml
- name: Check environment documentation
  run: handoffenv check . --strict
```

For a job summary, also run:
```sh
handoffenv check . --format markdown >> "$GITHUB_STEP_SUMMARY"
```

## Privacy and limitations

HandoffEnv does not execute or import scanned code, load .env, read the current
shell environment for values, contact a server, or send telemetry. Reports
show variable names and locations, not assignment values or source lines.
It reads the selected template file to identify assignment names.

This is an alpha static helper, not a secret scanner, configuration validator,
or parser for all languages. It does not resolve dynamic keys, JS destructuring,
template-literal expressions, full JS syntax, framework-specific settings,
external dependency config, or full YAML semantics. It can miss references or
report false positives (e.g. JS regex literals or Compose inline comments).
It skips symlinks, common build/vendor directories and files larger than 2 MB.
It does not implement .gitignore; use explicit --exclude globs.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Released under the MIT License.
