"""Opt-in real PlatformIO/API source-mode verification against an isolated PA OS server."""

import hashlib
from io import BytesIO
import json
import os
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

BASE = os.environ.get("PAOS_TEST_URL", "http://127.0.0.1:8830")


def call(path, data=None, raw=False):
    request = Request(
        BASE + "/api/" + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urlopen(request, timeout=30) as response:
        body = response.read()
        return body if raw else json.loads(body)


def run(project, revision, mode, action="compile"):
    job = call(
        "job",
        {
            "project": project,
            "source_mode": mode,
            "source_revision": revision,
            "action": action,
        },
    )
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        current = call("job")
        assert current["id"] == job["id"]
        if current["state"] != "running":
            return current
        time.sleep(0.2)
    raise AssertionError(
        "The real firmware job did not finish within the bounded verification time."
    )


project = call("projects/save", call("projects/new", {"template": "proximity-led"}))
path = "ide/draft/" + project["id"]
scaffold = call("ide/scaffold", {"mode": "hybrid"})
saved = call(path, {"expected_revision": 0, "files": [scaffold]})
job = run(project, saved["revision"], "hybrid")
assert job["state"] == "complete", job["log"]
manifest = call("artifact/" + job["artifact"] + "/manifest")
assert (
    manifest["source_mode"] == "hybrid"
    and manifest["source_revision"] == saved["revision"]
)
inspected = call(
    "ide/source",
    {"project": project, "source_mode": "hybrid", "source_revision": saved["revision"]},
)
assert (
    inspected["source_identity"]
    == manifest["source_identity"]
    == job["source_identity"]
)
assert inspected["revision"] == manifest["composition_sha256"]
assert (
    hashlib.sha256(call("artifact/" + job["artifact"], raw=True)).hexdigest()
    == manifest["images"]["firmware.bin"]["sha256"]
)
clean = run(project, saved["revision"], "hybrid", "clean")
assert (
    clean["state"] == "complete"
    and clean["stage"] == "clean"
    and "artifact" not in clean
)
scaffold = call("ide/scaffold", {"mode": "expert"})
saved = call(path, {"expected_revision": saved["revision"], "files": [scaffold]})
expert = run(project, saved["revision"], "expert")
assert expert["state"] == "complete", expert["log"]
assert expert["source_identity"] != job["source_identity"]
inspected = call(
    "ide/source",
    {"project": project, "source_mode": "expert", "source_revision": saved["revision"]},
)
assert any(f["path"] == "src/paos-runtime.cpp" for f in inspected["files"])
files = [
    {
        "path": "user/hooks.cpp",
        "content": "void paosUserLoop(){ this is invalid C++; }\n",
    }
]
saved = call(path, {"expected_revision": saved["revision"], "files": files})
failed = run(project, saved["revision"], "hybrid")
assert failed["state"] == "failed" and "artifact" not in failed
assert any(
    item["path"].endswith("src/user/hooks.cpp") and item["severity"] == "error"
    for item in failed["diagnostics"]
), failed
libraries = [{"name": "bblanchon/ArduinoJson", "version": "6.21.5"}]
files = [
    {
        "path": "user/hooks.cpp",
        "content": '#include <paos-runtime.h>\n#include <ArduinoJson.h>\nvoid paosUserSetup(){StaticJsonDocument<64> doc;doc["value"]=1;}\nvoid paosUserLoop(){}\n',
    },
    {"path": "user/dependencies.json", "content": json.dumps({"libraries": libraries})},
]
saved = call(path, {"expected_revision": saved["revision"], "files": files})
with_library = run(project, saved["revision"], "hybrid")
assert with_library["state"] == "complete", with_library["log"]
manifest = call("artifact/" + with_library["artifact"] + "/manifest")
assert any(
    p["name"] == "ArduinoJson" and p["version"] == "6.21.5"
    for p in manifest["libraries"]["packages"]
)
with ZipFile(
    BytesIO(
        call(
            "ide/source/export",
            {
                "project": project,
                "source_mode": "hybrid",
                "source_revision": saved["revision"],
            },
            raw=True,
        )
    )
) as archive:
    assert "include/paos-runtime.h" in archive.namelist()
    assert "src/user/hooks.cpp" in archive.namelist()
    assert "lib/ArduinoJson/ArduinoJson.h" in archive.namelist()
    assert json.loads(archive.read("libraries.lock.json")) == manifest["libraries"]
    for file in manifest["libraries"]["files"]:
        assert (
            hashlib.sha256(archive.read("lib/" + file["path"])).hexdigest()
            == file["sha256"]
        )
print(
    json.dumps(
        {
            "hybrid": job["artifact"],
            "expert": expert["artifact"],
            "library": with_library["artifact"],
            "checks": "real API compile/clean, source identities/manifests/artifact hash, GCC failure diagnostics and vendored library ZIP passed",
        }
    )
)
