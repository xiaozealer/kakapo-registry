import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import registry as reg

SOURCE = "https://github.com/maker/scenes"
MARKDOWN = """---
name: night-scenes
title: Night scenes
description: Direct quiet scenes set at night.
when: the reader asks for a night scene
needs: speak/1, music/1
license: MIT
---
Keep the voices close and leave room for silence.
"""


class SkillTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.entry = dict(id="maker.night-scenes", name="Night scenes", version="1.0.0",
                          description="Direct quiet scenes set at night.", repository=SOURCE,
                          revision="1" * 40, sha256="a" * 64, code_licence="MIT")

    def git(self, repo, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                                        "-c", "core.autocrlf=false", "-C", str(repo), *args], env=env).decode().strip()

    def commit(self, repo, files):
        if not (repo / ".git").exists():
            repo.mkdir(parents=True, exist_ok=True)
            self.git(repo, "init", "-q")
        for name, data in files.items():
            path = repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data if isinstance(data, bytes) else data.encode())
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", "Release")
        return self.git(repo, "rev-parse", "HEAD")

    def repo(self, markdown=MARKDOWN, **files):
        repo = self.tmp / "scenes"
        return repo, self.commit(repo, {"LICENSE": "MIT", "skills/night-scenes.md": markdown, **files})

    def describe(self, repo, sid="maker.night-scenes", licence="MIT", **kw):
        return reg.describe_skill(repo, SOURCE, sid, "1.0.0", licence, **kw)

    def run_cli(self, *args):
        """Run the real command line against a temporary registry."""
        folder = self.tmp / "registry"
        (folder / "plugins").mkdir(parents=True, exist_ok=True)
        out = io.StringIO()
        with (mock.patch.object(reg, "DIRECTORY", folder / "plugins"), mock.patch.object(reg, "SKILLS", folder / "skills"),
              mock.patch.object(sys, "argv", ["registry.py", *map(str, args)]), redirect_stdout(out)):
            reg.main()
        return out.getvalue()

    def list_skill(self, entry):
        path = self.tmp / "registry" / "skills" / f"{entry['id']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(entry))

    def test_listing(self):
        self.assertEqual(reg.validate_skill(self.entry, public=True), self.entry)
        for field, value in [("id", "night-scenes"), ("id", "maker.scenes.night"), ("id", "maker.1night"),
                             ("id", "maker.n"), ("id", "maker." + "n" * 42), ("id", "Maker.night-scenes"),
                             ("id", "maker.../x"), ("id", "qwen.night-scenes"), ("id", "kakapo.night-scenes"),
                             ("name", ""), ("name", "n" * 121), ("name", "two\nlines"), ("name", None),
                             ("description", "d" * 201), ("version", "1.0"), ("version", "01.0.0"),
                             ("revision", "main"), ("revision", "A" * 40), ("revision", "1" * 39),
                             ("sha256", "A" * 64), ("sha256", 1), ("code_licence", " "),
                             ("repository", "https://github.com/imposter/scenes"),
                             ("repository", SOURCE + ".git"), ("repository", SOURCE + "/tree/main"),
                             ("repository", "https://example.com/maker/scenes"),
                             ("kind", "skill"), ("download_url", "https://example.com/skill.md")]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                reg.validate_skill({**self.entry, field: value})
        for field in self.entry:
            with self.subTest(missing=field), self.assertRaises(ValueError):
                reg.validate_skill({k: v for k, v in self.entry.items() if k != field})

    def test_maintainer_alias(self):
        entry = dict(self.entry, id="kakapo.night-scenes", repository="https://github.com/xiaozealer/scenes")
        self.assertEqual(reg.validate_skill(entry), entry)

    def test_index(self):
        data = json.loads(reg.index({}, {"maker.night-scenes": self.entry, "maker.dawn": dict(self.entry, id="maker.dawn")}))
        self.assertEqual((list(data), data["schema"], data["plugins"]), (["schema", "plugins", "skills"], 1, []))
        self.assertEqual([row["id"] for row in data["skills"]], ["maker.dawn", "maker.night-scenes"])
        self.assertEqual(data["skills"][1], dict(self.entry, download_url="https://raw.githubusercontent.com/maker/scenes/"
                                                 + "1" * 40 + "/skills/night-scenes.md"))
        self.assertEqual(json.loads(reg.index({}))["skills"], [])

    def test_folder(self):
        folder = self.tmp / "skills"
        self.assertEqual(reg.read_skills(folder), {})
        folder.mkdir()
        path = folder / "maker.night-scenes.json"
        path.write_text(json.dumps(self.entry))
        self.assertEqual(reg.read_skills(folder), {"maker.night-scenes": self.entry})
        with self.assertRaises(ValueError):
            reg.read_entries(folder)  # a skill is never accepted as a plugin
        for name in ("maker.other.json", "night-scenes.md"):
            other = folder / name
            other.write_bytes(path.read_bytes())
            with self.subTest(name=name), self.assertRaises(ValueError):
                reg.read_skills(folder)
            other.unlink()
        path.write_text(json.dumps(dict(self.entry, name="n" * 121)))
        with self.assertRaisesRegex(ValueError, "maker.night-scenes.json: a skill title"):
            reg.read_skills(folder)
        path.write_text('{"name":"double",' + json.dumps(self.entry)[1:])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            reg.read_skills(folder)

    def test_markdown(self):
        fields = reg.parse_skill(MARKDOWN.encode())
        self.assertEqual((fields["name"], fields["title"]), ("night-scenes", "Night scenes"))
        self.assertEqual(reg.parse_skill(b"\xef\xbb\xbf" + MARKDOWN.replace("\n", "\r\n").encode()), fields)
        plain = "---\nname: bell\ndescription: A bell.\n---\nRing it."
        self.assertEqual(reg.parse_skill(plain.encode())["title"], "bell")
        reg.parse_skill(plain.replace("Ring it.", "x" * 8000).encode())
        for old, new in [("---\nname", "name"), ("\n---\nRing", "\nRing"), ("name: bell", "name: Bell"),
                         ("name: bell\n", ""), ("description: A bell.", "description:"),
                         ("A bell.", "x" * 201), ("A bell.", "A bell.\nwhen: " + "x" * 201),
                         ("A bell.", "A bell.\ntools: shell"), ("A bell.", "A bell.\nname: bell"),
                         ("A bell.", "A bell.\nno colon"), ("A bell.", "A bell.\ntitle:"),
                         ("A bell.", "A bell.\ntitle: " + "x" * 121), ("A bell.", "A bell.\nneeds: speak"),
                         ("A bell.", "A bell.\nneeds: speak/1, speak/1"), ("Ring it.", " \n"),
                         ("Ring it.", "x" * 8001), ("Ring it.", "hidden\u202etext"), ("Ring it.", "\x00")]:
            self.assertIn(old, plain)
            with self.subTest(old=old, new=new[:40]), self.assertRaises(ValueError):
                reg.parse_skill(plain.replace(old, new, 1).encode())
        for data in (b"---\nname: bell\n\xff", plain.encode() + b"\n" * reg.SKILL_BYTES):
            with self.assertRaises(ValueError):
                reg.parse_skill(data)

    def test_describe_committed_bytes(self):
        markdown = MARKDOWN.replace("\n", "\r\n").encode()
        repo, rev = self.repo(markdown, **{"other files/any name.bin": b"\0"})
        (repo / "skills/night-scenes.md").write_text("changed but not committed")
        record, data = self.describe(repo)
        self.assertEqual(data, markdown)
        self.assertEqual(record, dict(self.entry, revision=rev, sha256=hashlib.sha256(markdown).hexdigest()))

    def test_describe_refuses(self):
        repo, _ = self.repo(**{"skills/renamed.md": MARKDOWN, "skills/big.md": "x" * (reg.SKILL_BYTES + 1)})
        for sid, message in [("maker.missing", "commit the skill as"), ("maker.renamed", "calls itself"),
                             ("maker.big", "16 KB"), ("maker.../LICENSE", "one dot"), ("night-scenes", "one dot")]:
            with self.subTest(sid=sid), self.assertRaisesRegex(ValueError, message):
                self.describe(repo, sid)
        with self.assertRaisesRegex(ValueError, "license differs"):
            self.describe(repo, licence="Apache-2.0")
        with self.assertRaisesRegex(ValueError, "Git root"):
            self.describe(repo / "skills")
        (repo / "LICENSE").unlink()
        self.commit(repo, {})
        with self.assertRaisesRegex(ValueError, "include LICENSE"):
            self.describe(repo)

    def test_describe_refuses_link(self):
        repo, _ = self.repo()
        oid = self.git(repo, "rev-parse", "HEAD:LICENSE")
        self.git(repo, "update-index", "--add", "--cacheinfo", f"120000,{oid},skills/linked.md")
        self.git(repo, "commit", "-qm", "Link")
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.describe(repo, "maker.linked")

    def test_command_line(self):
        repo, rev = self.repo()
        entry = json.loads(self.run_cli("build-skill", "maker.night-scenes", repo, SOURCE,
                                        "--version", "1.0.0", "--licence", "MIT"))
        self.list_skill(entry)
        self.assertEqual(self.run_cli("check", "--public"), "0 valid plugins, 1 valid skills\n")
        self.assertEqual(json.loads(self.run_cli("index")), json.loads(reg.index({}, {entry["id"]: entry})))
        self.assertIn("maker.night-scenes@1.0.0 · skill", self.run_cli("list", "quiet"))
        self.assertEqual(self.run_cli("list", "absent"), "")
        # Later commits in the same repository must not break an older listing.
        self.commit(repo, {"skills/night-scenes.md": MARKDOWN + "Later advice.\n"})
        saved = self.tmp / "download.md"
        saved.write_text(MARKDOWN)
        self.assertIn(f"Matched maker.night-scenes {rev}",
                      self.run_cli("verify-skill", "maker.night-scenes", repo, "--file", saved))
        saved.write_text(MARKDOWN.replace("close", "clear"))
        with self.assertRaisesRegex(ValueError, "downloaded skill"):
            self.run_cli("verify-skill", "maker.night-scenes", repo, "--file", saved)
        for field, value in [("name", "Other"), ("description", "Other"), ("sha256", "b" * 64)]:
            self.list_skill({**entry, field: value})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "differs from the listing"):
                self.run_cli("verify-skill", "maker.night-scenes", repo)

    def test_updates_against_base(self):
        folder = self.tmp / "registry"
        before = self.commit(folder, {"plugins/.keep": ""})
        (folder / "plugins/.keep").unlink()
        self.list_skill(self.entry)
        self.run_cli("check", "--base", before)  # the base predates skills
        base = self.commit(folder, {})
        self.run_cli("check", "--base", base)
        for updates, message in [(dict(description="Changed."), "publish a new version"),
                                 (dict(version="1.1.0", revision="2" * 40), "publish a new version"),
                                 (dict(version="0.9.0", revision="2" * 40, sha256="b" * 64), "publish a new version"),
                                 (dict(repository=SOURCE + "-2"), "transfers")]:
            self.list_skill({**self.entry, **updates})
            with self.subTest(updates=updates), self.assertRaisesRegex(ValueError, message):
                self.run_cli("check", "--base", base)
        self.list_skill(dict(self.entry, version="1.1.0", revision="2" * 40, sha256="b" * 64))
        self.run_cli("check", "--base", base)
