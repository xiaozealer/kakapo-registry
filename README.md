# Kakapo community registry

Search independently released plugins and skills for [Kakapo](https://github.com/xiaozealer/kakapo). Authors keep their own source, licensing, releases and issue trackers. Studio reads the generated [marketplace index](index.json).

- A **plugin** is a worker or a book workflow. Its [listing](plugins/) points to a source revision and a specific release ZIP.
- A **skill** is one Markdown file of creative guidance for the assistant. Its [listing](skills/) points to that file at a source revision. A skill has no code, model or permissions of its own.

Both are optional and listed separately. Neither installs the other.

## Install a plugin

In a compatible Studio build, open **Settings → Skills & plugins → Community** and search the catalog. You can also paste a public GitHub repository or a direct HTTPS ZIP link, including one outside this directory. Check the publisher, source and requirements before confirming installation. A matching SHA-256 confirms which file you received. Workers can execute code on your computer.

Try [Cinematic Audiobook](https://github.com/xiaozealer/kakapo-cinematic-audiobook) to cast, direct and score a book. The original workflow ZIP needs the interface proposed in [Studio PR #17](https://github.com/xiaozealer/kakapo/pull/17). You can use either standalone skill without the workflow ZIP.

## Add a skill

In **Settings → Skills & plugins → Community**, search for a skill. Choose **Review skill** to inspect the exact Markdown, then **Import skill** to save a disabled copy. Select **Enable skill** after review. **In library** opens a matching copy you already have.

Try [Cinematic storytelling](skills/kakapo.cinematic-storytelling.json) for one scene or [Cinematic audiobook production](skills/kakapo.produce.json) for a longer project. A skill can influence what the assistant suggests. Read the instructions before enabling it.

## Browse or verify offline

Use Python 3.13 and Git. To verify a ZIP, check out the plugin repository at the exact revision in its listing first. A skill only needs a clone that contains its revision.

```sh
python3 registry.py list
python3 registry.py list book_workflow
python3 registry.py check --public
python3 registry.py verify kakapo.cinematic-audiobook ../kakapo-cinematic-audiobook --zip ../kakapo.cinematic-audiobook-1.0.0.zip
python3 registry.py verify-skill kakapo.cinematic-storytelling ../kakapo-cinematic-audiobook --file ../cinematic-storytelling.md
```

## Index format

`index.json` is generated. It has `"schema": 1`, a `plugins` array and a `skills` array. Plugin entries have not changed, so a reader that only knows `plugins` can ignore `skills`. A reader should treat a missing `skills` array as empty. The two arrays are separate namespaces: a plugin and a skill can share an ID.

Each skill has `id`, `name`, `version`, `description`, `repository`, `revision`, `sha256`, `code_licence` and a generated `download_url`:

```text
https://raw.githubusercontent.com/{owner}/{repo}/{revision}/skills/{slug}.md
```

The slug is the part of the ID after the dot. `sha256` covers the exact bytes of the file.

[Submit a listing by pull request](CONTRIBUTING.md) · [Apache-2.0 registry license](LICENSE). Each plugin and skill has its own terms.
