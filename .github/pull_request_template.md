## Summary

One concern per PR. Link the issue if there is one.

## Type

- [ ] Code
- [ ] Docs
- [ ] Tests
- [ ] Packaging / installer
- [ ] Release files

## Checklist

- [ ] One concern only.
- [ ] Runtime stays Python 3 standard library only, with no network access.
- [ ] Generated output stays offline: no CDN, remote font or remote script.
- [ ] This PR contains no secrets, tokens, keys, or credentials.
- [ ] I have the right to license this contribution under the repo licence (see LICENSE).

## Tests run

- [ ] `python tests/check_parser.py` (NF=0)
- [ ] `python tests/check_agree_mutations.py` and `python -I -X utf8 scripts/check_stdlib_only.py`
