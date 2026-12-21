<!-- Copyright (c) 2026 Systems Researcher. See LICENSE. -->

# Contributing

Issues and pull requests are welcome. Keep each pull request to one concern.

## Before you open a pull request

- Open an issue first for anything larger than a fix, so the approach can be agreed.
- Runtime code stays Python 3 standard library only, and generated output stays offline: no CDN, remote font or remote script.
- Add or update a row in `tests/check_parser.py` for any parser change, using a fixture in `tests/fixtures/`.
- Run the checks and paste the result in the pull request:

```text
python tests/check_parser.py
python tests/check_agree_mutations.py
python -I -X utf8 scripts/check_stdlib_only.py
python scripts/check_outputs_agree.py examples/qsysml-output
python tests/check_dashboard_ui.py   # needs Playwright, skips without it
python scripts/check_release.py
```

## Licence

By contributing you agree that your contribution is licensed under the MIT licence in `LICENSE`.

## Security

Report vulnerabilities privately as described in `SECURITY.md`, not in a public issue.
