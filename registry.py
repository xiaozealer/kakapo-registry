"""Kakapo directory. Standard library, Python 3.13. Never import or launch a plugin."""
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
SHIMS = {"ed3fcdfd9ac04dddacc30326fba4b4902136f2ba8d639b31c7b2f3ed567cf00c"}  # SDK v5
OPS = {s + "/1" for s in """chat convert_voice design_voice diarize edit_speech embed_speaker
emotion enhance music score_quality separate sfx speak transcribe translate""".split()}
RESERVED = set("""example acestep astar breezeblue demucs dots fishaudio funasr funaudiollm generic
indexteam kimberleyjensen nvidia openbmb openmoss qwen rikorose sarulab stabilityai voicestudio""".split())
# Maintainer-controlled publisher aliases.
OWNERS = {"kakapo": "xiaozealer"}
FIELDS = set("""id name version protocol kind description operations backends code_licence weights
commercial_use outputs repository revision sha256""".split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    require(len(pairs) == len(dict(pairs)), "duplicate JSON key")
    return dict(pairs)


def validate(entry, public=False):
    require(isinstance(entry, dict) and set(entry) == FIELDS, "unexpected or missing fields")
    for key in FIELDS - {"protocol", "operations", "backends"}:
        value = entry[key]
        require(isinstance(value, str) and value.strip() and value.isprintable() and len(value) <= 400
                and "fill in" not in value.lower(), f"invalid {key}")
    pid = entry["id"]
    require(len(pid) <= 100 and re.fullmatch(r"[a-z0-9][a-z0-9-]*(\.[a-z0-9][a-z0-9-]*)+", pid), "invalid id")
    require(re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", entry["version"], re.ASCII), "use X.Y.Z")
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
    require(re.fullmatch("[0-9a-f]{40}", entry["revision"]), "pin a full Git commit")
    require(re.fullmatch("[0-9a-f]{64}", entry["sha256"]), "pin the release ZIP SHA-256")
    prefix = pid.split(".")[0]
    require(prefix not in RESERVED, "reserved publisher")
    source = entry["repository"]
    owner = OWNERS.get(prefix, prefix)
    match = re.fullmatch(r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_-][A-Za-z0-9._-]*)", source)
    require(match and match[1].lower() == owner and not source.endswith(".git"), "check GitHub owner and URL")
    if workflow:
        require(entry["weights"] == "none", "workflows cannot ship model weights")
    return entry


def read_entries(folder=DIRECTORY, public=False):
    records = {}
    for path in sorted(folder.iterdir()):
        require(not path.is_symlink() and path.is_file() and path.suffix == ".json"
                and path.stat().st_size <= 16384, f"expected a small JSON file: {path.name}")
        try:
            entry = validate(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique), public)
            pid = entry["id"]
            require(path.stem == pid and pid not in records, "duplicate or mismatched ID")
            records[pid] = entry
        except ValueError as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
    return records


def check_update(previous, entry):
    def version(record):
        return tuple(map(int, record["version"].split(".")))
    require(previous["repository"] == entry["repository"], "review repository transfers separately")
    if previous != entry:
        require(version(entry) > version(previous) and entry["revision"] != previous["revision"]
                and entry["sha256"] != previous["sha256"], f"publish a new version, commit and ZIP for {entry['id']}")


def git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *args])


def package(repo):
    """Read committed blob bytes only. No checkout, content filters, hooks or worker execution."""
    require(Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve() == repo.resolve(),
            "point to an independent Git root")
    rev = git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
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


def index(entries):
    rows = []
    for pid, entry in sorted(entries.items()):
        version = entry["version"]
        link = f"{entry['repository']}/releases/download/v{version}/{pid}-{version}.zip"
        rows.append(dict(entry, download_url=link))
    return json.dumps({"schema": 1, "plugins": rows}, indent=2, ensure_ascii=False) + "\n"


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
    args = parser.parse_args()
    if args.action == "build":
        record, data = describe(args.repo, args.repository)
        if args.zip:
            with args.zip.open("xb") as out:
                out.write(data)
        print(json.dumps(record, indent=2, ensure_ascii=False))
        return
    entries = read_entries(public=getattr(args, "public", False))
    if args.action == "index":
        sys.stdout.write(index(entries))
    elif args.action == "list":
        for e in entries.values():
            if args.query.casefold() in json.dumps(e, ensure_ascii=False).casefold():
                print(f"{e['id']}@{e['version']} · {', '.join(e['operations'])} · {', '.join(e['backends'])}")
                print(e["description"], e["repository"], sep="\n")
    elif args.action == "verify":
        entry = entries[args.id]
        actual, data = describe(args.repo, entry["repository"])
        require(entry == actual, "commit, manifest or ZIP differs from the listing")
        if args.zip:
            require(args.zip.stat().st_size == len(data) and args.zip.read_bytes() == data, "ZIP mismatch")
        print("Matched", args.id, entry["revision"], entry["sha256"])
    else:
        if args.base:
            require(re.fullmatch("[0-9a-f]{40}", args.base), "use the full base commit")
            names = git(DIRECTORY.parent, "ls-tree", "--name-only", args.base + ":plugins").decode().splitlines()
            for pid, entry in entries.items():
                if pid + ".json" in names:
                    old = git(DIRECTORY.parent, "show", f"{args.base}:plugins/{pid}.json")
                    check_update(json.loads(old), entry)
        print(f"{len(entries)} valid listings")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"Registry error: {exc}")
