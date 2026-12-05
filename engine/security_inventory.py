"""Collect installed component, license and version-specific security evidence. Network refresh is opt-in."""

import argparse
import base64
from datetime import datetime, timezone
from email.parser import Parser
from hashlib import sha256
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import platform
import re
import sys
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from . import engineering_packages as packages, storage


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def file_hash(path):
    digest = sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(part)
    return digest.hexdigest()


def license_file(name):
    return any(
        s.startswith(("license", "licence", "copyright", "copying", "notice"))
        for s in Path(name).as_posix().lower().split("/")
    )


def python_inventory():
    rows = []
    for dist in metadata.distributions():
        meta = dist.metadata
        files = dist.files or []
        licenses, problems = [], []
        digest, total = sha256(), 0
        for entry in sorted(files, key=str):
            path = Path(dist.locate_file(entry)).resolve()
            name = entry.as_posix()
            if (
                not path.is_relative_to(Path(sys.prefix).resolve())
                or not path.is_file()
            ):
                problems.append(
                    {"file": name, "issue": "missing or outside Python installation"}
                )
                continue
            checksum = file_hash(path)
            size = path.stat().st_size
            total += size
            digest.update(packages.signatures.canonical([name, size, checksum]) + b"\n")
            if entry.hash and entry.hash.mode == "sha256":
                actual = (
                    base64.urlsafe_b64encode(bytes.fromhex(checksum))
                    .decode()
                    .rstrip("=")
                )
                if actual != entry.hash.value:
                    problems.append(
                        {"file": name, "issue": "installed content differs from RECORD"}
                    )
            if license_file(name) and path.suffix not in {".py", ".pyc"}:
                licenses.append({"path": name, "sha256": checksum})
        classifiers = [
            c for c in meta.get_all("Classifier", []) if c.startswith("License ::")
        ]
        declared = meta.get("License-Expression") or meta.get("License") or None
        if declared and len(declared) > 512:
            declared = "See distribution METADATA License field"
        rows.append(
            {
                "ecosystem": "PyPI",
                "name": meta["Name"],
                "version": dist.version,
                "license": declared,
                "license_classifiers": classifiers,
                "license_files": licenses,
                "source": meta.get("Home-page") or meta.get("Project-URL"),
                "files_listed": len(files),
                "observed_bytes": total,
                "inventory_sha256": digest.hexdigest() if files else None,
                "file_issues": problems,
                "requires": dist.requires or [],
            }
        )
    return sorted(rows, key=lambda row: row["name"].lower())


def debian_inventory(root):
    root = root.resolve()

    def inside(path):
        resolved = (root / path).resolve()
        if not resolved.is_relative_to(root):
            raise ValueError("Debian inventory path escapes its system root.")
        return resolved

    status = inside("var/lib/dpkg/status")
    release = inside("etc/os-release")
    if not release.is_file():
        release = inside("usr/lib/os-release")
    fields = dict(
        line.split("=", 1) for line in release.read_text().splitlines() if "=" in line
    )
    major = fields.get("VERSION_ID", "").strip('"').split(".")[0]
    if fields.get("ID", "").strip('"') != "debian" or not re.fullmatch(
        r"[0-9]+", major
    ):
        raise ValueError("A Debian system root with release identity is required.")
    rows = []
    for paragraph in status.read_text(encoding="utf-8").split("\n\n"):
        record = Parser().parsestr(paragraph)
        if record.get("Status") != "install ok installed":
            continue
        name, version = record["Package"], record["Version"]
        if not name or not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", name) or not version:
            raise ValueError("Invalid installed dpkg package identity.")
        source = re.fullmatch(
            r"([a-z0-9][a-z0-9+.-]*)(?: \(([^()]+)\))?", record.get("Source", name)
        )
        if not source:
            raise ValueError("Invalid Debian source package identity.")
        lic = inside(f"usr/share/doc/{name}/copyright")
        license_docs = (
            [{"path": lic.relative_to(root).as_posix(), "sha256": file_hash(lic)}]
            if lic.is_file()
            else []
        )
        rows.append(
            {
                "ecosystem": "Debian:" + major,
                "name": name,
                "version": version,
                "architecture": record["Architecture"],
                "source": source[1],
                "source_version": source[2] or re.sub(r"\+b\d+$", "", version),
                "license_files": license_docs,
            }
        )
    return rows


def platformio_inventory(root):
    rows = []
    for directory in ("platforms", "packages"):
        for marker in sorted((root / directory).glob("*/.piopm")):
            info = json.loads(marker.read_bytes())
            base = marker.parent
            digest, total, count = sha256(), 0, 0
            licenses, issues = [], []
            for path in sorted(base.rglob("*")):
                if path.is_symlink() or not path.resolve().is_relative_to(
                    base.resolve()
                ):
                    issues.append(
                        {
                            "file": path.relative_to(base).as_posix(),
                            "issue": "redirected entry",
                        }
                    )
                    continue
                if path.is_file():
                    name = path.relative_to(base).as_posix()
                    checksum, size = file_hash(path), path.stat().st_size
                    digest.update(
                        packages.signatures.canonical([name, size, checksum]) + b"\n"
                    )
                    total += size
                    count += 1
                    if license_file(name):
                        licenses.append({"path": name, "sha256": checksum})
            manifest = base / (
                "platform.json" if directory == "platforms" else "package.json"
            )
            doc = json.loads(manifest.read_bytes()) if manifest.is_file() else {}
            rows.append(
                {
                    "ecosystem": "PlatformIO",
                    "name": info["name"],
                    "version": info["version"],
                    "upstream": platformio_upstream(base, info, doc),
                    "source": doc.get("repository")
                    or info.get("spec", {}).get("owner"),
                    "license": doc.get("license"),
                    "license_files": licenses,
                    "file_issues": issues,
                    "files_listed": count,
                    "inventory_sha256": digest.hexdigest(),
                    "observed_bytes": total,
                }
            )
    return rows


def platformio_upstream(base, info, doc):
    name, version = info["name"], info["version"]
    repository = doc.get("repository", {})
    if (
        not isinstance(repository, dict)
        or doc.get("version") != version
        or doc.get("name") != name
    ):
        return None
    upstream = repository.get("url", "").removesuffix(".git")
    if name in {"tool-esptoolpy", "tool-scons"}:
        if name == "tool-esptoolpy":
            paths, project, repo = (
                [base / "esptool/__init__.py"],
                "esptool",
                "espressif/esptool",
            )
        else:
            paths, project, repo = (
                list(base.glob("scons-local-*/SCons/__init__.py")),
                "scons",
                "SCons/scons",
            )
        if upstream != "https://github.com/" + repo or len(paths) != 1:
            return None
        path = paths[0]
        if (
            not path.is_file()
            or not path.resolve().is_relative_to(base.resolve())
            or path.stat().st_size > 1024**2
        ):
            return None
        match = re.search(
            rb"""(?m)^__version__\s*=\s*["']([0-9]+\.[0-9]+\.[0-9]+)["']""",
            path.read_bytes(),
        )
        if match:
            return {
                "ecosystem": "PyPI",
                "name": project,
                "version": match[1].decode(),
                "evidence": path.relative_to(base).as_posix(),
                "sha256": file_hash(path),
            }
    if (
        name == "espressif32"
        and upstream == "https://github.com/platformio/platform-espressif32"
    ):
        ref = "v" + version
    elif (
        name == "framework-arduinoespressif32"
        and upstream == "https://github.com/espressif/arduino-esp32"
    ):
        suffix = re.search(r"\+sha\.([0-9a-f]{7,40})$", version)
        if not suffix:
            return None
        ref = suffix[1]
    elif (
        name.startswith("toolchain-")
        and upstream == "https://github.com/espressif/crosstool-NG"
    ):
        suffix = re.fullmatch(r"[0-9.]+\+([0-9]{4}r[0-9]+-patch[0-9]+)", version)
        if not suffix:
            return None
        ref = "esp-" + suffix[1]
    else:
        return None
    return {"repository": upstream, "ref": ref, "scope": "upstream repository commit"}


def get_json(url, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urlopen(request, timeout=10) as response:
        raw = response.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError("Advisory response exceeds the size limit.")
    return json.loads(raw), sha256(raw).hexdigest()


def advisories(row, cache, refresh):
    ecosystem, name, version = row["ecosystem"], row["name"], row["version"]
    upstream = row.get("upstream") if ecosystem == "PlatformIO" else None
    if upstream and upstream.get("ecosystem") == "PyPI":
        return {
            **advisories(upstream, cache, refresh),
            "upstream": upstream,
            "scope": "identified upstream Python release",
        }
    if ecosystem.startswith("Debian:"):
        name, version = row["source"], row["source_version"]
    elif ecosystem != "PyPI" and not upstream:
        return {
            "status": "NOT_VERIFIED",
            "reason": "No matching advisory ecosystem configured.",
        }
    identity = [ecosystem, name, version]
    if upstream:
        identity += [upstream["repository"], upstream["ref"]]
    key = sha256(packages.signatures.canonical(identity)).hexdigest()
    path = cache / (key + ".json")
    if not refresh:
        if path.is_file():
            saved = json.loads(path.read_bytes())
            if saved.get("identity") != identity or saved.get("status") != "queried":
                raise ValueError("Advisory cache identity or status mismatch.")
            return {**saved, "retrieval": "offline snapshot"}
        return {
            "status": "NOT_VERIFIED",
            "reason": "No cached version-specific advisory response.",
        }
    try:
        hashes = []
        if ecosystem == "PyPI":
            url = f"https://pypi.org/pypi/{quote(name, safe='')}/{quote(version, safe='')}/json"
            doc, digest = get_json(url)
            normalize = lambda s: re.sub(r"[-_.]+", "-", s).lower()
            if (
                normalize(doc["info"]["name"]) != normalize(name)
                or doc["info"]["version"] != version
            ):
                raise ValueError("Public release response identity mismatch.")
            records = doc["vulnerabilities"]
            hashes.append(digest)
        else:
            url = "https://api.osv.dev/v1/query"
            if upstream:
                repo = upstream["repository"].removeprefix("https://github.com/")
                api = f"https://api.github.com/repos/{repo}/commits/{quote(upstream['ref'], safe='')}"
                commit, digest = get_json(api)
                if not re.fullmatch("[a-f0-9]{40}", commit["sha"]):
                    raise ValueError("Invalid upstream commit identity.")
                hashes.append(digest)
                query = {"commit": commit["sha"]}
            else:
                query = {
                    "package": {"ecosystem": ecosystem, "name": name},
                    "version": version,
                }
            records = []
            for _ in range(100):
                page, digest = get_json(url, query)
                if not isinstance(page, dict) or set(page) - {
                    "vulns",
                    "next_page_token",
                }:
                    raise ValueError("Invalid OSV query response.")
                records.extend(page.get("vulns", []))
                hashes.append(digest)
                if not page.get("next_page_token"):
                    break
                query["page_token"] = page["next_page_token"]
            else:
                raise ValueError("Advisory pagination incomplete.")
        if not isinstance(records, list):
            raise ValueError("Missing version-specific advisory list.")
        findings = [
            {
                "id": a["id"],
                "aliases": a.get("aliases", []),
                "fixed_in": a.get("fixed_in", []),
                "link": a.get("link")
                or "https://osv.dev/vulnerability/" + quote(a["id"]),
            }
            for a in records
            if not a.get("withdrawn")
        ]
        result = {
            "identity": identity,
            "status": "queried",
            "queried_at": timestamp(),
            "source": url,
            "response_sha256": hashes,
            "findings": findings,
        }
        if upstream:
            result.update(
                upstream=upstream,
                commit=commit["sha"],
                commit_source=api,
                scope=upstream["scope"],
            )
        storage.atomic_write(path, packages.signatures.canonical(result))
        return result
    except (OSError, URLError, ValueError, KeyError, TypeError) as error:
        return {"status": "NOT_VERIFIED", "reason": str(error), "identity": identity}


def collect(data, cache, refresh=False, debian_root=None, platformio_root=None):
    rows = python_inventory()
    if debian_root:
        rows.extend(debian_inventory(debian_root))
    if platformio_root:
        rows.extend(platformio_inventory(platformio_root))
    with packages.registry(data) as catalog:
        for row in catalog.status()["packages"]:
            doc = catalog._verify(catalog._signed(row["id"], row["version"]))
            for spec in doc["files"].values():
                catalog.contents(spec, lambda _: None)
            rows.append(
                {
                    "ecosystem": "ParanodE",
                    "name": row["id"],
                    "version": row["version"],
                    "active": row["active"],
                    "source": row["source"],
                    "license": row["license"],
                    "signer": row["signer"],
                    "inventory_sha256": row["digest"],
                    "files": doc["files"],
                    "requires": row["dependencies"],
                }
            )
    for row in rows:
        row["vulnerabilities"] = advisories(row, cache, refresh)
    return {
        "schema": 1,
        "observed_at": timestamp(),
        "python_host": packages.host_target(),
        "python": platform.python_version(),
        "interpreter_sha256": file_hash(Path(sys.executable)),
        "debian_root_collected": debian_root is not None,
        "platformio_cache_collected": platformio_root is not None,
        "components": rows,
        "advisory_queries": sum(
            r["vulnerabilities"]["status"] == "queried" for r in rows
        ),
        "components_with_findings": sum(
            bool(r["vulnerabilities"].get("findings")) for r in rows
        ),
        "unverified_advisories": sum(
            r["vulnerabilities"]["status"] != "queried" for r in rows
        ),
        "missing_license_evidence": [
            r["name"]
            for r in rows
            if not any(
                r.get(k) for k in ("license", "license_files", "license_classifiers")
            )
        ],
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", required=True, type=Path)
    cli.add_argument("--cache", required=True, type=Path)
    cli.add_argument("--output", required=True, type=Path)
    cli.add_argument("--debian-root", type=Path)
    cli.add_argument("--platformio-root", type=Path)
    cli.add_argument("--refresh", action="store_true")
    args = cli.parse_args()
    report = collect(
        args.data, args.cache, args.refresh, args.debian_root, args.platformio_root
    )
    storage.atomic_write(args.output, json.dumps(report, indent=2).encode())
    print(json.dumps({k: v for k, v in report.items() if k != "components"}))


if __name__ == "__main__":
    main()
