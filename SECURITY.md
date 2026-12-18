<!-- Copyright (c) 2026 Systems Researcher. See LICENSE. -->

# Security Policy

## Reporting a vulnerability

Report security issues privately via a
[GitHub security advisory](https://github.com/systems-researcher/sysmlv2-dependency-visualizer/security/advisories/new).
Please do not open a public issue for a suspected vulnerability. A pull request with the fix is also welcome.

We aim to acknowledge reports within 5 business days. Please include the
affected version (see RELEASE-INFO.txt), reproduction steps, and impact.

## Scope notes

The tool reads files from a directory you name and writes five files to an output directory you name. It opens no network connection, holds no credentials and runs no code from the analysed model. The areas worth reporting are path handling (an output directory that escapes the intended location), unsafe handling of hostile file or package names in the generated HTML, and the browser launch behind `--open`.

## General support

Non-security questions: open an issue at https://github.com/systems-researcher/sysmlv2-dependency-visualizer/issues.
