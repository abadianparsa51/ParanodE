"""Mandatory native release gates; engineering batch success cannot replace them."""

import hashlib, json
from pathlib import Path

GATES = (
    "arm64_boot",
    "qt_qml_desktop",
    "reference_design",
    "thirty_studios",
    "unified_model",
    "single_engine",
    "native_studio_sdk",
    "real_engines_hardware",
    "browser_free_runtime",
    "installable_image",
    "target_resources",
)


def evaluate(root):
    root = Path(root)
    path = root / ".work/development/native-release-evidence.json"
    try:
        evidence = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        evidence = {}
    if not isinstance(evidence, dict):
        evidence = {}
    result = {}
    for gate in GATES:
        record = evidence.get(gate, {})
        if not isinstance(record, dict):
            record = {}
        artifacts = record.get("artifacts", [])
        criteria = record.get("acceptance_criteria", [])
        execution = record.get("execution_result", {})
        valid = (
            record.get("status") == "VERIFIED"
            and isinstance(artifacts, list)
            and bool(artifacts)
            and isinstance(record.get("verification_command"), str)
            and bool(record["verification_command"].strip())
            and isinstance(record.get("project_revision"), str)
            and bool(record["project_revision"].strip())
            and isinstance(record.get("limitations"), list)
            and isinstance(execution, dict)
            and type(execution.get("exit_code")) is int
            and execution["exit_code"] == 0
            and isinstance(criteria, list)
            and bool(criteria)
            and all(
                isinstance(item, dict)
                and isinstance(item.get("criterion"), str)
                and bool(item["criterion"].strip())
                and item.get("passed") is True
                for item in criteria
            )
        )
        if not isinstance(artifacts, list):
            artifacts = []
        for artifact in artifacts:
            try:
                file = (root / artifact["path"]).resolve()
                file.relative_to(root.resolve())
                if valid and file.is_file():
                    digest = hashlib.sha256()
                    with file.open("rb") as stream:
                        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                            digest.update(chunk)
                    valid = digest.hexdigest() == artifact["sha256"]
                else:
                    valid = False
            except (OSError, ValueError, KeyError, TypeError):
                valid = False
        result[gate] = "VERIFIED" if valid else "NOT_VERIFIED"
    return result
