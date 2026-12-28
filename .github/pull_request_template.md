Keep the section that applies and delete the other.

## Plugin listing

- Plugin ID and version
- Source commit and release ZIP link
- Test platform, Studio revision, backend and Python version
- Example prompt and expected result
- Code, model and output terms, network access and storage

- [ ] I control the repository or have maintainer authorization.
- [ ] Only the listing changed. The exact release ZIP passed `registry.py verify`.
- [ ] Studio static and runtime checks passed, including cancellation and recovery.

## Skill listing

- Skill ID and version
- Link to the Markdown file at the listed commit
- Example prompt and expected result, with the Studio revision and assistant model you used

- [ ] I control the repository or have maintainer authorization.
- [ ] Only the listing changed. The committed file passed `registry.py verify-skill`.
- [ ] The commit is pushed and tagged.
