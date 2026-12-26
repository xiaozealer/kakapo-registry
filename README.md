# Kakapo community registry

Search independently released plugins for [Kakapo](https://github.com/xiaozealer/kakapo). Authors keep their own source, licensing, releases and issue trackers. Each [listing](plugins/) points to a source revision and a specific release ZIP. Studio reads the generated [marketplace index](index.json).

## Install a plugin

In a compatible Studio build, open **Settings → Plugins** and search the community catalog. You can also paste a public GitHub repository or a direct HTTPS ZIP link, including one outside this directory. Check the publisher, source and requirements before confirming installation. A matching SHA-256 confirms which file you received. Workers can execute code on your computer.

Try [Cinematic Audiobook](https://github.com/xiaozealer/kakapo-cinematic-audiobook) to cast, direct and score a book. The marketplace and book workflows require a build containing [Studio PR #17](https://github.com/xiaozealer/kakapo/pull/17). Studio 0.5.5 predates these features.

## Browse or verify offline

Use Python 3.13 and Git. To verify a ZIP, check out the plugin repository at the exact revision in its listing first.

```sh
python3 registry.py list
python3 registry.py list book_workflow
python3 registry.py check --public
python3 registry.py verify kakapo.cinematic-audiobook ../kakapo-cinematic-audiobook --zip ../kakapo.cinematic-audiobook-1.0.0.zip
```

[Submit a listing by pull request](CONTRIBUTING.md) · [Apache-2.0 registry license](LICENSE). Each plugin has its own terms.
