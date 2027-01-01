# Instructions for AI coding agents

These instructions are for AI agents that change this repository. To *use* Revly in another project, see the agent skill in [`skills/revly/SKILL.md`](skills/revly/SKILL.md).

- **Layout.** `src/revly/core.py`: document model (YAML, Markdown, text), round logic, page rendering, commands. `src/revly/word.py`: reads Word documents (`.docx`) with the standard library. `src/revly/assets/`: the page script and styles, inlined into every page. `src/revly/skill.py`: the skill commands. `skills/revly/`: the agent skill, packaged as `revly/skill`. `tests/`: `unittest` tests. `examples/`: neutral sample documents. `docs/`: the user documentation; the README stays a short introduction and quick start.
- **Run the tests** before every commit: `uv run python -m unittest discover -s tests -v`.
- **The page is one offline file.** No network requests, no external resources. Escape every document value.
- **Keep the export format stable** (`review-feedback/2`). A change to it needs a new format name and a reader for the old one.
- **Every element that takes feedback must export it**, and the counters and filters must count the same set. After a change to the page, build the examples, give feedback on a file, a section, an entry, an attribute and a general note, edit a text, submit, and check the JSON.
- **Keep it generic.** No names, paths or data of real people, companies or projects in code, tests, examples or commit messages.
- **Commits:** Conventional Commits, no attribution trailers.
- **Documentation and CHANGELOG** change with the code they describe.
- **Releases.** Update the version in `pyproject.toml` and `src/revly/__init__.py`, the two links to the install steps (`blob/vX.Y.Z` in `README.md` and `docs/agent-skill.md`) and `CHANGELOG.md`. After the merge, push the tag `vX.Y.Z` on `main`: `.github/workflows/release.yml` builds, tests and publishes to PyPI. A version on PyPI can never be uploaded again, so check the branch before the tag.
- **The README is also the project page on PyPI.** `pyproject.toml` makes its links absolute and replaces the chart. After a change to the README, look at the built text: `uv build`, then the `METADATA` file in the wheel.
