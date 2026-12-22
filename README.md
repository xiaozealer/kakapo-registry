# Kakapo community registry

A directory of independently released audio plugins for Kakapo. Authors keep their own repositories, licenses, release ZIPs and issue trackers. This repository stores one [JSON listing](plugins/kakapo.nightfall.json) per plugin and tools to validate, rebuild and compare releases.

| Plugin | What it makes | Operation | Backend | Status |
| --- | --- | --- | --- | --- |
| [Nightfall](plugins/kakapo.nightfall.json) | Stereo forest, rain, wind, thunder and a synthetic kākāpō | `sfx/1` | CPU · no weights | Local example |

## Browse offline

Run these commands here with Git and Python 3.13. The local example expects a sibling `kakapo-nightfall` checkout.

```sh
python3 registry.py list
python3 registry.py list sfx/1
python3 registry.py check
python3 registry.py verify kakapo.nightfall ../kakapo-nightfall
python3 registry.py build ../kakapo-nightfall local:kakapo-nightfall --zip ../nightfall.zip
python3 registry.py verify kakapo.nightfall ../kakapo-nightfall --zip ../nightfall.zip
```

**Check the publisher and the code before setup.** A matching hash confirms the listed bytes. It says nothing about what a plugin or its dependencies will do. Plugins execute with your permissions. For a release you trust, open **Models → Add Plugin…**, choose the ZIP, review its requirements and select **Set Up**. Studio does not fetch or auto-install registry entries.

[Submit or review a plugin](CONTRIBUTING.md) · [Apache-2.0](LICENSE) for the registry. Each linked project has its own terms.

## Before a public release

The local record is deliberately rejected by `python3 registry.py check --public`. Bind `kakapo` in `OWNERS` to the actual GitHub owner, regenerate the listing with the real repository URL, update the example commands and status above, and require `check --public` in CI. Attach the exact generated ZIP to the author's release. Keep local folders, accounts and tokens out of metadata.
