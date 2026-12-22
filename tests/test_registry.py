import json
import tempfile
import unittest
from pathlib import Path

import registry as reg


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.entry = dict(id="maker.bell", name="Bell", version="1.0.0", protocol=1,
                          description="A bell", operations=["sfx/1"], backends=["cpu"],
                          code_licence="Apache-2.0", weights="none", commercial_use="yes",
                          outputs="unrestricted", repository="https://github.com/maker/bell",
                          revision="1" * 40, sha256="a" * 64)

    def test_public(self):
        self.assertEqual(reg.validate(self.entry, public=True), self.entry)

    def test_block_local(self):
        with self.assertRaises(ValueError):
            reg.validate(dict(self.entry, id="kakapo.nightfall", repository="local:kakapo-nightfall"), public=True)

    def test_bad_fields(self):
        for field, value in [("revision", "main"), ("sha256", "a" * 63), ("verified", True),
                             ("id", "../escape"), ("id", "qwen.test"), ("id", "kakapo.test"),
                             ("protocol", True), ("backends", []), ("operations", ["sfx/99"]),
                             ("repository", "https://github.com/imposter/bell"),
                             ("repository", "https://github.com/maker/../path"),
                             ("code_licence", "fill in"), ("weights", ""), ("commercial_use", "maybe")]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                reg.validate({**self.entry, field: value})

    def test_metadata_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            entry = folder / "maker.bell.json"
            entry.write_text(json.dumps(self.entry))
            self.assertEqual(reg.read_entries(folder), {"maker.bell": self.entry})
            for name in ("maker.bell2.json", "worker.py"):
                other = folder / name
                other.write_bytes(entry.read_bytes())
                with self.assertRaises(ValueError):
                    reg.read_entries(folder)
                other.unlink()
            entry.write_text('{"name":"double",' + json.dumps(self.entry)[1:])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                reg.read_entries(folder)

    def test_version_changes(self):
        for updates in (dict(revision="b" * 40), dict(version="0.9.0"), dict(sha256="3" * 64)):
            with self.assertRaises(ValueError):
                reg.check_update(self.entry, {**self.entry, **updates})
        reg.check_update(self.entry, self.entry)
        reg.check_update(self.entry, dict(self.entry, version="1.1.0", revision="b"*40, sha256="2"*64))
