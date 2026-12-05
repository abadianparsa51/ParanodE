"""Prepare offline profile media from a signed, single-architecture Debian binary index."""

import argparse
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from http.client import IncompleteRead
import io
import json
import lzma
import os
import operator
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from . import (
    engineering_packages as packages,
    package_profiles,
    package_sources,
    storage,
)

MIRROR = "https://deb.debian.org/debian/"
RELATION = re.compile(
    r"([a-z0-9][a-z0-9+.-]*)(?::([a-z0-9-]+))?(?:\s*\((<<|<=|=|>=|>>)\s*([^ )]+)\))?"
)
FIELDS = {
    "Package",
    "Version",
    "Architecture",
    "Multi-Arch",
    "Depends",
    "Pre-Depends",
    "Provides",
    "Conflicts",
    "Breaks",
    "Essential",
    "SHA256",
    "Filename",
    "Size",
    "Installed-Size",
    "Source",
}
COMPARE = {
    "<<": operator.lt,
    "<=": operator.le,
    "=": operator.eq,
    ">=": operator.ge,
    ">>": operator.gt,
}


def binary_records(compressed, arch):
    with lzma.open(io.BytesIO(compressed), "rt", encoding="utf-8") as lines:
        row, key = {}, None
        for line in lines:
            if not line.strip():
                if row.get("Architecture") in (arch, "all"):
                    yield row
                row, key = {}, None
            elif line.startswith((" ", "\t")):
                if key in FIELDS:
                    row[key] += " " + line.strip()
            else:
                key, value = line.rstrip("\n").split(":", 1)
                if key in FIELDS:
                    row[key] = value.strip()
        if row.get("Architecture") in (arch, "all"):
            yield row


def relation(term):
    match = RELATION.fullmatch(term.strip())
    if not match:
        raise ValueError(f"Unsupported binary relationship: {term}")
    return match.groups()


def resolve(records, arch, roots):
    # Publisher-only dependencies. Neither package is needed on the native desktop.
    from debian.debian_support import Version
    from pysat.solvers import Minisat22

    by_name, providers = {}, defaultdict(list)
    for row in records:
        name = row["Package"]
        if name in by_name:
            previous = Version(by_name[name]["Version"])
            current = Version(row["Version"])
            if previous == current and by_name[name]["SHA256"] != row["SHA256"]:
                raise ValueError(
                    f"Ambiguous {name} payload at the same Debian version."
                )
            if previous >= current:
                continue
        by_name[name] = row
    for name, row in by_name.items():
        providers[name].append((name, row["Version"]))
        for provided in filter(None, row.get("Provides", "").split(",")):
            virtual, qualifier, op, version = relation(provided)
            if qualifier or op not in (None, "="):
                raise ValueError(f"Unsupported versioned Provides: {provided}")
            providers[virtual].append((name, version))

    @lru_cache(maxsize=None)
    def candidates(term):
        name, qualifier, op, required = relation(term)
        if qualifier not in (None, "any", "native", arch):
            return ()
        found = []
        for candidate, version in providers.get(name, ()):
            if qualifier == "any" and by_name[candidate].get("Multi-Arch") != "allowed":
                continue
            if op:
                if version is None:
                    continue
                left, right = Version(version), Version(required)
                if not COMPARE[op](left, right):
                    continue
            found.append(candidate)
        return tuple(sorted(set(found), key=lambda item: (item != name, item)))

    essentials = sorted(
        name for name, row in by_name.items() if row.get("Essential") == "yes"
    )
    pending = deque(sorted(set(roots) | set(essentials)))
    clauses, ids, edges = [], {}, {}

    def variable(name):
        return ids.setdefault(name, len(ids) + 1)

    for name in pending:
        if name not in by_name:
            raise ValueError(f"Missing requested Debian binary {name}.")
        clauses.append([variable(name)])
    while pending:
        name = pending.popleft()
        if name in edges:
            continue
        edges[name] = []
        row = by_name[name]
        for field in ("Pre-Depends", "Depends"):
            for group in filter(None, row.get(field, "").split(",")):
                options = [
                    item
                    for alternative in group.split("|")
                    for item in candidates(alternative)
                ]
                edges[name].append(options)
                clauses.append([-variable(name), *(variable(item) for item in options)])
                pending.extend(item for item in options if item not in edges)
    for name in edges:
        for field in ("Breaks", "Conflicts"):
            for term in filter(None, by_name[name].get(field, "").split(",")):
                for other in candidates(term):
                    if other != name and other in edges:
                        clauses.append([-ids[name], -ids[other]])
    with Minisat22(bootstrap_with=clauses) as solver:
        if not solver.solve():
            raise ValueError(
                "No co-installable Debian closure satisfies the requested tools and Essential packages."
            )
        enabled = set(solver.get_model())
    choices = {
        name: [next(item for item in group if ids[item] in enabled) for group in groups]
        for name, groups in edges.items()
        if ids[name] in enabled
    }
    closures = {}
    for root in sorted(roots):
        selected, queue = set(), deque([root, *essentials])
        while queue:
            name = queue.popleft()
            if name not in selected:
                selected.add(name)
                queue.extend(choices[name])
        closures[root] = sorted(selected)
    selected = sorted(set().union(*closures.values()))
    return closures, {
        name: {**by_name[name], "resolved_dependencies": sorted(set(choices[name]))}
        for name in selected
    }


def cached_archive(row, cache, fetch):
    name, checksum, size = row["Filename"], row["SHA256"], int(row["Size"])
    if (
        not re.fullmatch(
            r"pool/main/(?:[a-zA-Z0-9+._~-]+/)+[a-zA-Z0-9+._~-]+\.deb", name
        )
        or any(part in (".", "..") for part in name.split("/"))
        or not packages.matches(checksum, packages.DIGEST, 64)
        or not 0 < size <= packages.MAX_BUNDLE
    ):
        raise ValueError("Unsafe or oversized Debian archive in the signed index.")
    return verified_payload(
        cache / (checksum + ".deb"),
        {"sha256": checksum, "bytes": size},
        MIRROR + name,
        fetch,
    )


def verified_payload(path, expected, url, fetch):
    size = expected["bytes"]
    if path.exists():
        with path.open("rb") as stream:
            if packages.transfer(stream, lambda _: None, size) != expected:
                raise ValueError(f"Cached archive failed verification: {path.name}")
        return path
    if not fetch:
        raise ValueError(f"Offline cache lacks {path.name}.")
    for attempt in range(3):
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temp = Path(handle.name)
        try:
            with urlopen(url, timeout=30) as response, temp.open("wb") as out:
                actual = packages.transfer(response, out.write, size)
                if actual["bytes"] < size:
                    raise IncompleteRead(b"", size - actual["bytes"])
                if actual != expected:
                    raise ValueError(f"Downloaded archive failed verification: {url}")
            os.replace(temp, path)
            return path
        except (URLError, TimeoutError, IncompleteRead) as error:
            if (
                attempt == 2
                or isinstance(error, HTTPError)
                and 400 <= error.code < 500
                and error.code != 429
            ):
                raise RuntimeError(f"Could not retrieve {url}: {error}") from error
            time.sleep(attempt + 1)
        finally:
            temp.unlink(missing_ok=True)


def plan(inrelease, index, keyring, arch, verifier, selected=None):
    compressed, provenance = package_sources.verified_index(
        inrelease, index, keyring, arch, verifier
    )
    profiles = {
        p: package_profiles.DEBIAN_TOOLS[p]
        for p in (selected or package_profiles.DEBIAN_TOOLS)
    }
    roots = set().union(*profiles.values())
    closures, records = resolve(binary_records(compressed, arch), arch, roots)
    return {
        **provenance,
        "profiles": profiles,
        "tool_closures": closures,
        "packages": records,
        "archive_bytes": sum(int(row["Size"]) for row in records.values()),
    }


def verify_archives(records, cache, fetch):
    def check(item):
        name, row = item
        try:
            cached_archive(row, cache, fetch)
        except (ValueError, RuntimeError, OSError) as exc:
            return name, str(exc)
        return name, None

    with ThreadPoolExecutor(max_workers=8) as pool:
        return {
            name: error for name, error in pool.map(check, records.items()) if error
        }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("inrelease", "index", "keyring", "cache", "output"):
        cli.add_argument("--" + arg, required=True, type=Path)
    cli.add_argument("--arch", choices=("arm64", "amd64"), required=True)
    cli.add_argument("--gpgv", default="gpgv")
    cli.add_argument(
        "--fetch",
        action="store_true",
        help="Download missing archives from the Debian mirror.",
    )
    cli.add_argument(
        "--profile", choices=sorted(package_profiles.DEBIAN_TOOLS), action="append"
    )
    args = cli.parse_args()
    lock = plan(
        args.inrelease, args.index, args.keyring, args.arch, args.gpgv, args.profile
    )
    records, total = lock["packages"], lock["archive_bytes"]
    args.cache.mkdir(parents=True, exist_ok=True)
    missing_bytes = sum(
        int(row["Size"])
        for row in records.values()
        if not (args.cache / (row["SHA256"] + ".deb")).is_file()
    )
    if shutil.disk_usage(args.cache).free < missing_bytes:
        raise ValueError("Insufficient storage for the Debian archive cache.")
    print(
        f"Resolved {len(records)} binaries, {total} archive bytes. Verifying payloads.",
        flush=True,
    )
    missing = verify_archives(records, args.cache, args.fetch)
    if missing:
        lock.update(scope="Incomplete archive cache", missing=missing)
        storage.atomic_write(
            args.output.with_suffix(".incomplete.json"),
            json.dumps(lock, indent=2).encode(),
        )
        cli.exit(
            1, f"{len(missing)} archives unavailable. Verified downloads retained.\n"
        )
    lock["scope"] = "Verified binary payloads, Essential, Depends and Pre-Depends"
    storage.atomic_write(
        args.output, json.dumps(lock, indent=2, sort_keys=True).encode()
    )
    print(f"Verified {len(records)} Debian archives.")


if __name__ == "__main__":
    main()
