# Contributing

Thanks for improving Hermes Tweet.

## Development

1. Install dependencies with `uv sync --python 3.12 --group dev`.
2. Make focused changes.
3. Run `bin/check-local`. It runs every check a change must pass.
4. Keep public docs accurate and avoid private implementation details.

## Pull requests

- Explain the user-facing behavior change.
- Include tests for code changes.
- Update README, bundled skills, or discoverability docs when behavior changes.
- Do not weaken lint, type, coverage, security, dependency, or package checks.

## Releases

Select the version tag for `workflow_dispatch`. The protected `pypi` environment
requires approval before publishing. See the [publication checklist](../docs/PUBLICATION_CHECKLIST.md).
