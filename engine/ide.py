"""Generated firmware inspection and isolated user source revisions."""

from difflib import unified_diff
from io import BytesIO
import json
from pathlib import PureWindowsPath
import re
import time
from zipfile import ZIP_DEFLATED, ZipFile

from .project import content_digest, firmware

MAX_FILES = 20
MAX_FILE_BYTES = 64 * 1024
MAX_DRAFT_BYTES = 128 * 1024
MAX_HISTORY_BYTES = 64 * 1024 * 1024
MAX_REVISIONS = 1000
MAX_REQUEST_BYTES = 800 * 1024
EXTENSIONS = {".c", ".cc", ".cpp", ".h", ".hpp", ".json", ".ini"}
COMPONENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,79}")


class Conflict(ValueError):
    pass


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS firmware_drafts (
        project_id TEXT NOT NULL, revision INTEGER NOT NULL, saved_ms INTEGER NOT NULL,
        files TEXT NOT NULL, PRIMARY KEY (project_id, revision)
    )""")


def generated_files(generated):
    return [
        {"path": "src/main.cpp", "content": generated["source"], "readonly": True},
        {"path": "platformio.ini", "content": generated["ini"], "readonly": True},
        {
            "path": "scenario.ir.json",
            "content": json.dumps(generated["plan"], indent=2),
            "readonly": True,
        },
        {
            "path": "packages.lock.json",
            "content": json.dumps(generated["packages"], indent=2),
            "readonly": True,
        },
    ]


def inspect_generated(project):
    generated = firmware(project)
    return {
        "source_mode": generated["source_mode"],
        "source_identity": generated["source_identity"],
        "revision": content_digest([generated["ini"], generated["source"]]),
        "topology": generated["topology"],
        "scenario": generated["revision"],
        "files": generated_files(generated),
    }


def archive_files(files):
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for file in files:
            archive.writestr(file["path"], file["content"])
    return buffer.getvalue()


def valid_path(path):
    if not isinstance(path, str):
        return False
    parts = path.split("/")
    return (
        2 <= len(parts) <= 5
        and parts[0] == "user"
        and len(path) <= 180
        and PureWindowsPath(parts[-1]).suffix in EXTENSIONS
        and all(
            COMPONENT.fullmatch(part)
            and not part.endswith(".")
            and not PureWindowsPath(part).is_reserved()
            for part in parts[1:]
        )
    )


def checked_files(files):
    if not isinstance(files, list) or len(files) > MAX_FILES:
        raise ValueError(f"A source draft can contain up to {MAX_FILES} user files.")
    paths = set()
    result = []
    total_bytes = 0
    for file in files:
        if (
            not isinstance(file, dict)
            or not valid_path(file.get("path"))
            or not isinstance(file.get("content"), str)
        ):
            raise ValueError(
                "Choose a supported text file path within user/. Generated files are read-only."
            )
        path, content = file["path"], file["content"]
        lowered = path.casefold()
        if lowered in paths or any(
            lowered.startswith(other + "/") or other.startswith(lowered + "/")
            for other in paths
        ):
            raise ValueError("A source draft contains conflicting file paths.")
        paths.add(lowered)
        if "\x00" in content:
            raise ValueError("Draft files must contain UTF-8 text.")
        size = len(content.encode("utf-8"))
        total_bytes += size
        if size > MAX_FILE_BYTES or total_bytes > MAX_DRAFT_BYTES:
            raise ValueError(
                "Source draft limits are 64 KiB per file and 128 KiB per revision."
            )
        result.append({"path": path, "content": content})
    return sorted(result, key=lambda file: file["path"])


def require_project(db, project_id):
    if (
        db.execute(
            """SELECT 1 FROM engineering_projects WHERE id = ?
                  UNION ALL SELECT 1 FROM projects WHERE id = ? LIMIT 1""",
            (project_id, project_id),
        ).fetchone()
        is None
    ):
        raise FileNotFoundError(
            "Save the PA OS project before working on user source drafts."
        )


def snapshot(db, project_id, revision=None):
    if revision is None:
        row = db.execute(
            """SELECT revision, saved_ms, files FROM firmware_drafts
            WHERE project_id = ? ORDER BY revision DESC LIMIT 1""",
            (project_id,),
        ).fetchone()
    elif revision == 0:
        row = None
    else:
        row = db.execute(
            """SELECT revision, saved_ms, files FROM firmware_drafts
            WHERE project_id = ? AND revision = ?""",
            (project_id, revision),
        ).fetchone()
        if row is None:
            raise FileNotFoundError("The requested source revision does not exist.")
    return (
        {"revision": row[0], "saved_ms": row[1], "files": json.loads(row[2])}
        if row
        else {
            "revision": 0,
            "saved_ms": None,
            "files": [],
        }
    )


def draft(db, project_id, revision=None):
    require_project(db, project_id)
    current = snapshot(db, project_id, revision)
    return {
        **current,
        "history": [
            {"revision": row[0], "saved_ms": row[1]}
            for row in db.execute(
                """SELECT revision, saved_ms FROM firmware_drafts
            WHERE project_id = ? ORDER BY revision DESC""",
                (project_id,),
            )
        ],
    }


def save_draft(db, project_id, expected_revision, files):
    if (
        type(expected_revision) is not int
        or not 0 <= expected_revision <= MAX_REVISIONS
    ):
        raise ValueError("Expected the current source revision.")
    files = checked_files(files)
    db.execute("BEGIN IMMEDIATE")
    require_project(db, project_id)
    current = snapshot(db, project_id)
    if expected_revision != current["revision"]:
        raise Conflict(
            "Source revision changed. Reload the saved revision before editing it."
        )
    if files == current["files"]:
        return draft(db, project_id)
    encoded = json.dumps(files, ensure_ascii=False, separators=(",", ":"))
    used = db.execute(
        """SELECT COALESCE(SUM(LENGTH(CAST(files AS BLOB))), 0) FROM firmware_drafts
        WHERE project_id = ?""",
        (project_id,),
    ).fetchone()[0]
    if (
        expected_revision == MAX_REVISIONS
        or used + len(encoded.encode("utf-8")) > MAX_HISTORY_BYTES
    ):
        raise ValueError(
            "This project's source history is full. Export the current source and start a new project."
        )
    db.execute(
        "INSERT INTO firmware_drafts VALUES (?, ?, ?, ?)",
        (project_id, expected_revision + 1, time.time_ns() // 1_000_000, encoded),
    )
    return draft(db, project_id)


def diff(db, project_id, revision):
    require_project(db, project_id)
    old = snapshot(db, project_id, revision)
    current = snapshot(db, project_id)
    before = {file["path"]: file["content"] for file in old["files"]}
    after = {file["path"]: file["content"] for file in current["files"]}
    files = []
    for path in sorted(before.keys() | after.keys()):
        if before.get(path) == after.get(path):
            continue
        patch = unified_diff(
            before.get(path, "").splitlines(keepends=True),
            after.get(path, "").splitlines(keepends=True),
            f"a/{path}" if path in before else "/dev/null",
            f"b/{path}" if path in after else "/dev/null",
        )
        content = "".join(
            line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
            for line in patch
        )
        files.append(
            {
                "path": path,
                "patch": content,
                "change": (
                    "modified"
                    if path in before and path in after
                    else "added" if path in after else "deleted"
                ),
            }
        )
    return {
        "base_revision": old["revision"],
        "revision": current["revision"],
        "files": files,
    }
