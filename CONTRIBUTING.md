# List a plugin

Keep your project in its own Git repository. Start with `kakapo plugins new` for a worker, or see [Cinematic Audiobook](https://github.com/xiaozealer/kakapo-cinematic-audiobook) for a workflow. Keep `plugin.toml` at the root, include your code license, SDK notices, versions and terms for models and outputs, and document setup, network access, storage and hardware. Use a lowercase GitHub owner as the publisher in `publisher.name`. The starter namespace `example` and built-in publishers are reserved. Independent plugin authors do not sign the Studio CLA.

## Prepare a release

1. Use a three-part version. Run `kakapo plugins check .`. For a worker, include locked dependencies, no weights, and three supported cases per operation in `tests/golden.json`. Run `kakapo plugins check . --run` in an isolated environment you trust and confirm cancellation passed. For a data-only workflow, test installation, preview, execution and removal with a disposable book in Studio. Record Studio revision, OS, backend, Python version and results in the PR.
2. Commit your changes. From the registry checkout, use the following commands with your own owner and repository. The build reads **committed HEAD only**. It prints the listing and writes a new ZIP without overwriting existing files. Use a fresh filename for each release.

```sh
python3 registry.py build ../my-bell https://github.com/maker/my-bell --zip ../maker.bell-1.0.0.zip > ../listing.json
cp ../listing.json plugins/maker.bell.json
python3 registry.py check
python3 registry.py verify maker.bell ../my-bell --zip ../maker.bell-1.0.0.zip
```

3. Tag that commit as `vX.Y.Z` and attach the ZIP named `publisher.name-X.Y.Z.zip` to the matching GitHub release. A GitHub-generated source archive has different bytes. Submit **only** `plugins/publisher.name.json` by pull request. Link the release and include a short demo or reproducible prompt. Updates replace the same entry with a higher version, new revision and new digest. The index is generated on main after merge. Leave index.json unchanged in your submission.

## Review and removal

- Check ownership and release provenance independently. Verify the author controls both repository and namespace. Treat ownership transfers as new submissions. Review the source at the full commit, lockfiles, network behavior, permissions and model terms. The CLI only checks the declared URL format and owner, never contacts the remote and never runs a worker.
- Use a clean local checkout at the pinned commit and a separately downloaded release ZIP with `verify`. Only committed regular files are supported, up to 2,000 files and 50 MB. Use portable filenames. GitHub workflows and Git metadata are omitted. When the SDK changes, review the upstream shim digest before adding it to the allowlist.
- Run the static Studio check first. Perform any execution tests separately in a disposable environment without secrets. Registry CI validates listings and checks updates against the base commit. Never run a plugin in registry CI. Reject self-verification, unsupported licensing claims, changed releases at the same version or skipped cancellation.
- To report a broken listing or request removal, open a registry issue with the ID, version and evidence. Report sensitive issues privately to the maintainers. Remove suspect entries pending investigation and require a new review before relisting. Removal does not uninstall existing copies.
