"""Kakapo directory. Standard library, Python 3.13. Never import or launch a plugin, or act on a skill."""
import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent / "plugins"
SKILLS = DIRECTORY.parent / "skills"
SHIMS = {"ed3fcdfd9ac04dddacc30326fba4b4902136f2ba8d639b31c7b2f3ed567cf00c"}  # SDK v5
OPS = {s + "/1" for s in """chat convert_voice design_voice diarize edit_speech embed_speaker
emotion enhance music score_quality separate sfx speak transcribe translate""".split()}
RESERVED = set("""example acestep astar breezeblue demucs dots fishaudio funasr funaudiollm generic
indexteam kimberleyjensen nvidia openbmb openmoss qwen rikorose sarulab stabilityai voicestudio""".split())
# Maintainer-controlled publisher aliases.
OWNERS = {"kakapo": "xiaozealer"}
FIELDS = set("""id name version protocol kind description operations backends code_licence weights
commercial_use outputs repository revision sha256""".split())
SKILL_FIELDS = set("id name version description repository revision sha256 code_licence".split())
# Studio's Markdown contract, copied from conversation/skills.py. Change both together.
SKILL_KEYS = set("name description when title needs license author".split())
SKILL_NAME = r"[a-z][a-z0-9-]{1,40}"
SKILL_BYTES = 16 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    require(len(pairs) == len(dict(pairs)), "duplicate JSON key")
    return dict(pairs)


def check_text(entry, keys):
    for key in keys:
        value = entry[key]
        require(isinstance(value, str) and value.strip() and value.isprintable() and len(value) <= 400, f"invalid {key}")


def check_release(entry):
    """Identity, publisher and pinned source. The same rules for plugins and skills."""
    pid = entry["id"]
    require(len(pid) <= 100 and re.fullmatch(r"[a-z0-9][a-z0-9-]*(\.[a-z0-9][a-z0-9-]*)+", pid), "invalid id")
    require(re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", entry["version"], re.ASCII), "use X.Y.Z")
    require(re.fullmatch("[0-9a-f]{40}", entry["revision"]), "pin a full Git commit")
    require(re.fullmatch("[0-9a-f]{64}", entry["sha256"]), "pin the SHA-256 of the released file")
    prefix = pid.split(".")[0]
    require(prefix not in RESERVED, "reserved publisher")
    source = entry["repository"]
    owner = OWNERS.get(prefix, prefix)
    match = re.fullmatch(r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_-][A-Za-z0-9._-]*)", source)
    require(match and match[1].lower() == owner and not source.endswith(".git"), "check GitHub owner and URL")


def validate(entry, public=False):
    require(isinstance(entry, dict) and set(entry) == FIELDS, "unexpected or missing fields")
    text = FIELDS - {"protocol", "operations", "backends"}
    check_text(entry, text)
    for key in text:
        require("fill in" not in entry[key].lower(), f"invalid {key}")
    check_release(entry)
    require(type(entry["protocol"]) is int and entry["protocol"] == 1, "unsupported protocol")
    require(entry["kind"] in ("workflow", "worker"), "unknown plugin kind")
    workflow = entry["kind"] == "workflow"
    kinds = {"book_workflow/1"} if workflow else OPS
    targets = {"studio"} if workflow else {"cpu", "mlx", "cuda", "remote"}
    for key, choices in (("operations", kinds), ("backends", targets)):
        values = entry[key]
        require(isinstance(values, list) and values and all(isinstance(x, str) and x in choices for x in values)
                and values == sorted(set(values)), f"invalid or repeated {key}")
    require(entry["commercial_use"] in ("yes", "conditional", "no"), "commercial_use")
    require(entry["outputs"] in ("unrestricted", "non-commercial", "conditional", "attribution"), "outputs")
    if workflow:
        require(entry["weights"] == "none", "workflows cannot ship model weights")
    return entry


def validate_skill(entry, public=False):
    require(isinstance(entry, dict) and set(entry) == SKILL_FIELDS, "unexpected or missing fields")
    check_text(entry, SKILL_FIELDS)
    check_release(entry)
    _, _, slug = entry["id"].partition(".")
    require(re.fullmatch(SKILL_NAME, slug), "a skill ID is publisher.skill-name with one dot")
    require(len(entry["name"]) <= 120, "a skill title is at most 120 characters")
    require(len(entry["description"]) <= 200, "a skill description is at most 200 characters")
    return entry


def read_entries(folder=DIRECTORY, public=False, check=validate):
    records = {}
    if not folder.exists():  # Git does not keep an empty folder, so a registry without listings has none.
        return records
    for path in sorted(folder.iterdir()):
        require(not path.is_symlink() and path.is_file() and path.suffix == ".json"
                and path.stat().st_size <= 16384, f"expected a small JSON file: {path.name}")
        try:
            entry = check(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique), public)
            pid = entry["id"]
            require(path.stem == pid and pid not in records, "duplicate or mismatched ID")
            records[pid] = entry
        except ValueError as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
    return records


def read_skills(folder=SKILLS, public=False):
    return read_entries(folder, public, validate_skill)


def check_update(previous, entry):
    def version(record):
        return tuple(map(int, record["version"].split(".")))
    require(previous["repository"] == entry["repository"], "review repository transfers separately")
    if previous != entry:
        require(version(entry) > version(previous) and entry["revision"] != previous["revision"]
                and entry["sha256"] != previous["sha256"], f"publish a new version, commit and file for {entry['id']}")


def check_updates(base, entries, folder):
    """Compare with the listings at a base commit, which may predate the folder."""
    names = git(DIRECTORY.parent, "ls-tree", "--name-only", base, folder + "/").decode().splitlines()
    for pid, entry in entries.items():
        path = f"{folder}/{pid}.json"
        if path in names:
            check_update(json.loads(git(DIRECTORY.parent, "show", f"{base}:{path}")), entry)


def git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *args])


def commit(repo, revision="HEAD"):
    require(Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve() == repo.resolve(),
            "point to an independent Git root")
    return git(repo, "rev-parse", "--verify", revision + "^{commit}").decode().strip()


def package(repo):
    """Read committed blob bytes only. No checkout, content filters, hooks or worker execution."""
    rev = commit(repo)
    files = git(repo, "ls-tree", "-rlz", rev).split(b"\0")[:-1]
    require(0 < len(files) <= 2000, "expected 1–2000 files")
    total = 0
    blobs = {}
    for line in files:
        meta, name = line.decode().split("\t", 1)
        mode, kind, oid, size = meta.split()
        require(kind == "blob" and mode in ("100644", "100755"), "regular files only")
        total += int(size)
        require(total <= 50_000_000, "release exceeds 50 MB")
        parts = name.split("/")
        require(all(re.fullmatch(r"[A-Za-z0-9_.-]+", p) and not p.endswith(".")
                    and (not p.startswith(".") or p in (".github", ".gitignore", ".gitattributes"))
                    for p in parts), f"unsupported path: {name}")
        require(name.lower() not in blobs, f"case collision: {name}")
        blobs[name.lower()] = (name, oid)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, oid in sorted(blobs.values()):
            if name.startswith((".github/", ".gitignore", ".gitattributes")):
                continue
            info = zipfile.ZipInfo(name)  # fixed timestamp, stored without compression
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, git(repo, "cat-file", "blob", oid))
    return rev, out.getvalue()


def describe(repo, source):
    rev, data = package(repo)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        m = tomllib.loads(z.read("plugin.toml").decode())
        require("LICENSE" in z.namelist(), "include LICENSE")
        if "_vs_worker.py" in z.namelist():
            require(hashlib.sha256(z.read("_vs_worker.py")).hexdigest() in SHIMS, "unrecognized SDK shim")
        workflow = "book_workflow" in m
        if workflow:
            require(set(m) == {"plugin", "licence", "about", "book_workflow"}, "a workflow has no worker or model")
            spec = m["book_workflow"]
            order = ["split", "cast", "direct", "generate", "score", "export"]
            steps = spec.get("steps", [])
            require("score" in steps and steps == [s for s in order if s in steps], "invalid workflow order")
            require("generate" in steps or not set(steps).intersection(order[:3]), "missing generation step")
            layers = spec.get("layers", [])
            require(isinstance(layers, list) and layers and len(set(layers)) == len(layers)
                    and set(layers) <= {"effects", "music", "ambience"}, "invalid layers")
            for skill in m["plugin"].get("skills", []):
                require(skill.endswith(".md") and skill in z.namelist(), "skill missing")
        for variant in m.get("variant", []):
            require(variant.get("entry", "worker.py") in z.namelist(), "worker entry missing")
    p, terms = m["plugin"], m["licence"]
    require(terms.get("verified", False) is False, "remove self-verification")
    record = dict(id=p["id"], name=p["name"], version=p["version"], protocol=p.get("protocol", 1),
                  description=m["about"]["en"], kind="workflow" if workflow else "worker",
                  operations=["book_workflow/1"] if workflow else sorted(op["contract"] for op in m["op"]),
                  backends=["studio"] if workflow else sorted({v["backend"] for v in m["variant"]}), code_licence=p["code_licence"],
                  weights=terms["weights"], commercial_use=terms["commercial_use"], outputs=terms["outputs"],
                  repository=source, revision=rev, sha256=hashlib.sha256(data).hexdigest())
    return validate(record), data


def parse_skill(data):
    """Studio's rules for one Markdown file: a flat header, then guidance. Nothing is evaluated."""
    require(len(data) <= SKILL_BYTES, "a skill file is at most 16 KB")
    text = data.decode("utf-8").removeprefix("\ufeff").replace("\r\n", "\n")
    require(text.startswith("---\n"), "a skill starts with front matter")
    require(all(ch.isprintable() or ch in "\n\t" for ch in text), "a skill holds printable text only")
    head, end, body = text[4:].partition("\n---\n")
    require(end, "skill front matter ends with ---")
    fields = {}
    for line in head.splitlines():
        key, colon, value = line.partition(":")
        key = key.strip()
        require(colon and key in SKILL_KEYS and key not in fields, f"unknown or repeated skill front matter: {key[:40]}")
        fields[key] = " ".join(value.split())
    require(re.fullmatch(SKILL_NAME, fields.get("name", "")), "a skill needs a short lowercase name")
    require(0 < len(fields.get("description", "")) <= 200, "a skill needs a description of at most 200 characters")
    require(len(fields.get("when", "")) <= 200, "skill when is at most 200 characters")
    require(0 < len(body.strip()) <= 8000, "a skill needs a body of at most 8000 characters")
    require(0 < len(fields.setdefault("title", fields["name"])) <= 120, "a skill title is 1–120 characters")
    if "needs" in fields:
        needs = [n.strip() for n in fields["needs"].split(",")]
        require(len(set(needs)) == len(needs) and all(len(n) <= 80 and re.fullmatch(r"[a-z][a-z0-9_-]*/[0-9]+", n)
                for n in needs), "use distinct operation IDs such as speak/1, music/1 in needs")
    return fields


def describe_skill(repo, source, sid, version, licence, revision="HEAD"):
    """Read one committed file. The rest of the repository can hold anything."""
    slug = sid.partition(".")[2]
    require(re.fullmatch(SKILL_NAME, slug), "a skill ID is publisher.skill-name with one dot")
    path = f"skills/{slug}.md"
    rev = commit(repo, revision)
    blobs = {}
    for line in git(repo, "ls-tree", "-lz", rev, path, "LICENSE").split(b"\0")[:-1]:
        meta, name = line.decode().split("\t", 1)
        mode, kind, oid, size = meta.split()
        require(kind == "blob" and mode in ("100644", "100755"), f"{name} must be a regular file")
        blobs[name] = (oid, size)
    require("LICENSE" in blobs, "include LICENSE")
    require(path in blobs, f"commit the skill as {path}")
    oid, size = blobs[path]
    require(int(size) <= SKILL_BYTES, "a skill file is at most 16 KB")
    data = git(repo, "cat-file", "blob", oid)
    fields = parse_skill(data)
    require(fields["name"] == slug, f"the skill calls itself {fields['name']}, not {slug}")
    require(fields.get("license", licence) == licence, "the skill's license differs from code_licence")
    record = dict(id=sid, name=fields["title"], version=version, description=fields["description"],
                  repository=source, revision=rev, sha256=hashlib.sha256(data).hexdigest(), code_licence=licence)
    return validate_skill(record), data


def index(entries, skills=None):
    rows = []
    for pid, entry in sorted(entries.items()):
        version = entry["version"]
        link = f"{entry['repository']}/releases/download/v{version}/{pid}-{version}.zip"
        rows.append(dict(entry, download_url=link))
    files = []
    for sid, entry in sorted((skills or {}).items()):
        raw = entry["repository"].replace("https://github.com/", "https://raw.githubusercontent.com/", 1)
        files.append(dict(entry, download_url=f"{raw}/{entry['revision']}/skills/{sid.partition('.')[2]}.md"))
    return json.dumps({"schema": 1, "plugins": rows, "skills": files}, indent=2, ensure_ascii=False) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    cmd.add_parser("index", help="write the public marketplace catalog to stdout")
    lint = cmd.add_parser("check")
    lint.add_argument("--public", action="store_true")
    lint.add_argument("--base", help="compare existing listings with a base commit")
    cmd.add_parser("list").add_argument("query", nargs="?", default="")
    build = cmd.add_parser("build", help="print a listing from HEAD and optionally save the ZIP")
    build.add_argument("repo", type=Path)
    build.add_argument("repository")
    build.add_argument("--zip", type=Path)
    check = cmd.add_parser("verify", help="compare a checkout and optionally its release ZIP to the listing")
    check.add_argument("id")
    check.add_argument("repo", type=Path)
    check.add_argument("--zip", type=Path)
    build = cmd.add_parser("build-skill", help="print a listing for one skill from HEAD")
    build.add_argument("id")
    build.add_argument("repo", type=Path)
    build.add_argument("repository")
    build.add_argument("--version", required=True)
    build.add_argument("--licence", required=True)
    check = cmd.add_parser("verify-skill", help="compare a clone and optionally a downloaded skill to the listing")
    check.add_argument("id")
    check.add_argument("repo", type=Path)
    check.add_argument("--file", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        record, data = describe(args.repo, args.repository)
        if args.zip:
            with args.zip.open("xb") as out:
                out.write(data)
        print(json.dumps(record, indent=2, ensure_ascii=False))
        return
    if args.action == "build-skill":
        record, _ = describe_skill(args.repo, args.repository, args.id, args.version, args.licence)
        print(json.dumps(record, indent=2, ensure_ascii=False))
        return
    public = getattr(args, "public", False)
    entries, skills = read_entries(DIRECTORY, public), read_skills(SKILLS, public)
    if args.action == "index":
        sys.stdout.write(index(entries, skills))
    elif args.action == "list":
        for e in entries.values():
            if args.query.casefold() in json.dumps(e, ensure_ascii=False).casefold():
                print(f"{e['id']}@{e['version']} · {', '.join(e['operations'])} · {', '.join(e['backends'])}")
                print(e["description"], e["repository"], sep="\n")
        for e in skills.values():
            if args.query.casefold() in json.dumps(dict(e, kind="skill"), ensure_ascii=False).casefold():
                print(f"{e['id']}@{e['version']} · skill")
                print(e["description"], e["repository"], sep="\n")
    elif args.action == "verify":
        entry = entries[args.id]
        actual, data = describe(args.repo, entry["repository"])
        require(entry == actual, "commit, manifest or ZIP differs from the listing")
        if args.zip:
            require(args.zip.stat().st_size == len(data) and args.zip.read_bytes() == data, "ZIP mismatch")
        print("Matched", args.id, entry["revision"], entry["sha256"])
    elif args.action == "verify-skill":
        entry = skills[args.id]
        actual, data = describe_skill(args.repo, entry["repository"], args.id, entry["version"],
                                      entry["code_licence"], entry["revision"])
        require(entry == actual, "commit or Markdown differs from the listing")
        if args.file:
            require(args.file.stat().st_size == len(data) and args.file.read_bytes() == data, "downloaded skill mismatch")
        print("Matched", args.id, entry["revision"], entry["sha256"])
    else:
        if args.base:
            require(re.fullmatch("[0-9a-f]{40}", args.base), "use the full base commit")
            check_updates(args.base, entries, "plugins")
            check_updates(args.base, skills, "skills")
        print(f"{len(entries)} valid plugins, {len(skills)} valid skills")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"Registry error: {exc}")
