"""Inventory the actual archives of prepared Debian engineering media without installing them."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import posixpath
import re
import tarfile

from . import debian_profiles, security_inventory as inventory, storage


def documentation(archive):
    from debian.arfile import ArFile

    documents, links = {}, {}
    with archive.open("rb") as stream:
        ar = ArFile(fileobj=stream)
        (name,) = [name for name in ar.getnames() if name.startswith("data.tar")]
        with tarfile.open(fileobj=ar.getmember(name), mode="r|*") as data:
            for entry in data:
                path = entry.name.removeprefix("./")
                if not path.startswith("usr/share/doc/"):
                    continue
                if entry.issym() or entry.islnk():
                    base = posixpath.dirname(path) if entry.issym() else ""
                    target = posixpath.normpath(
                        posixpath.join(base, entry.linkname)
                    ).lstrip("/")
                    if target.startswith("usr/share/doc/"):
                        links[path] = target
                elif path.endswith("/copyright") and entry.isfile():
                    file = data.extractfile(entry)
                    checksum = sha256()
                    for part in iter(lambda: file.read(65536), b""):
                        checksum.update(part)
                    documents[path] = checksum.hexdigest()
    return documents, links


def lookup_license(name, documents, links):
    path = f"usr/share/doc/{name}/copyright"
    seen = set()
    while path not in seen and len(seen) < 32:
        seen.add(path)
        if path in documents:
            return {"path": path, **documents[path]}
        parts = path.split("/")
        for i in range(len(parts), 0, -1):
            prefix = "/".join(parts[:i])
            if prefix in links:
                path = "/".join([links[prefix], *parts[i:]])
                break
        else:
            break
    return None


def source_identity(row):
    match = re.fullmatch(
        r"([a-z0-9][a-z0-9+.-]*)(?: \(([^()]+)\))?", row.get("Source", row["Package"])
    )
    if not match:
        raise ValueError("Invalid source package in signed Debian index.")
    return match[1], match[2] or re.sub(r"\+b\d+$", "", row["Version"])


def osv(sources):
    versions = sorted(set(sources))
    evidence, batches = {}, []
    url = "https://api.osv.dev/v1/querybatch"
    for i in range(0, len(versions), 16):
        subset = versions[i : i + 16]
        queries = [
            {"version": v, "package": {"ecosystem": "Debian:13", "name": n}}
            for n, v in subset
        ]
        try:
            data, digest = inventory.get_json(url, {"queries": queries})
            results = data["results"]
            if not isinstance(results, list) or len(results) != len(queries):
                raise ValueError("Incomplete OSV batch response.")
            batches.append(
                {
                    "source": url,
                    "queried_at": inventory.timestamp(),
                    "response_sha256": digest,
                    "queries": subset,
                }
            )
            for pair, result in zip(subset, results):
                if not isinstance(result, dict) or set(result) - {
                    "vulns",
                    "next_page_token",
                }:
                    raise ValueError("Invalid OSV batch result.")
                if result.get("next_page_token"):
                    evidence[pair] = {
                        "status": "NOT_VERIFIED",
                        "reason": "Incomplete OSV pagination.",
                    }
                else:
                    evidence[pair] = {
                        "status": "queried",
                        "batch": len(batches) - 1,
                        "ids": [item["id"] for item in result.get("vulns", [])],
                    }
        except (OSError, ValueError, TypeError, KeyError) as error:
            for pair in subset:
                evidence[pair] = {"status": "NOT_VERIFIED", "reason": str(error)}
    return evidence, batches


def collect(lock, cache, refresh, snapshot=None, available_only=False):
    planned = lock["packages"]
    records = {
        n: r
        for n, r in planned.items()
        if not available_only or (cache / (r["SHA256"] + ".deb")).is_file()
    }
    documents, links, conflicts = {}, {}, set()

    def scan(item):
        name, row = item
        archive = debian_profiles.cached_archive(row, cache, False)
        return name, documentation(archive)

    with ThreadPoolExecutor(max_workers=3) as pool:
        for name, (files, refs) in pool.map(scan, records.items()):
            for path, digest in files.items():
                if path in documents and documents[path]["sha256"] != digest:
                    conflicts.add(path)
                documents[path] = {"binary": name, "sha256": digest}
            for path, target in refs.items():
                if path in links and links[path] != target:
                    conflicts.add(path)
                links[path] = target
    for path in conflicts:
        documents.pop(path, None)
        links.pop(path, None)
    identities = {n: source_identity(r) for n, r in records.items()}
    advisory, batches = {}, []
    if snapshot:
        batches = snapshot["batches"]
        for n, v, result in snapshot["by_source"]:
            if (
                result["status"] == "queried"
                and [n, v] in batches[result["batch"]]["queries"]
            ):
                advisory[n, v] = result
    if refresh:
        new, extra = osv(set(identities.values()) - advisory.keys())
        for result in new.values():
            if "batch" in result:
                result["batch"] += len(batches)
        advisory.update(new)
        batches = [*batches, *extra]
    entries = []
    for name, row in sorted(records.items()):
        src, version = identities[name]
        entries.append(
            {
                "name": name,
                "version": row["Version"],
                "arch": row["Architecture"],
                "source": src,
                "source_version": version,
                "filename": row["Filename"],
                "sha256": row["SHA256"],
                "bytes": int(row["Size"]),
                "copyright": lookup_license(name, documents, links),
                "advisories": advisory.get((src, version), {"status": "NOT_VERIFIED"}),
            }
        )
    return {
        "scope": "Prepared Debian archive contents",
        "observed_at": inventory.timestamp(),
        "index_sha256": lock["index_sha256"],
        "query_batches": batches,
        "packages": entries,
        "missing_archives": sorted(planned.keys() - records.keys()),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("lock", "cache", "output"):
        cli.add_argument("--" + arg, required=True, type=Path)
    cli.add_argument("--refresh", action="store_true")
    cli.add_argument("--advisory-snapshot", type=Path)
    cli.add_argument(
        "--available-only",
        action="store_true",
        help="Inventory the verified subset and list missing archives.",
    )
    args = cli.parse_args()
    report = collect(
        json.loads(args.lock.read_bytes()),
        args.cache,
        args.refresh,
        (
            json.loads(args.advisory_snapshot.read_bytes())
            if args.advisory_snapshot
            else None
        ),
        args.available_only,
    )
    storage.atomic_write(args.output, json.dumps(report, indent=2).encode())
    print(f"Inventoried {len(report['packages'])} Debian payloads.")
