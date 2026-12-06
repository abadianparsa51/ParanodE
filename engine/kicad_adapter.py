"""Typed UPM PCB mapping and bounded execution of the installed KiCad engine."""

from copy import deepcopy
import base64, hashlib, json, math, os, re, subprocess, sys, tempfile, threading
from pathlib import Path
from . import circuit, kicad_schematic, project_core
from .native_app_sessions import MAX_FILE_BYTES

SLOT = threading.BoundedSemaphore(1)
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,100}")
MAX_ARTIFACT = MAX_FILE_BYTES
MAX_TRACKS = 1024


def validate(model, registry, layout):
    if not isinstance(layout, dict) or set(layout) != {
        "width_mm",
        "height_mm",
        "placements",
    }:
        raise ValueError("PCB requires dimensions and explicit footprint placements.")
    for key in ("width_mm", "height_mm"):
        value = layout[key]
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or not 1 <= value <= 500
        ):
            raise ValueError("PCB dimensions must be finite within 1–500 mm.")
    parts = model["hardware"]["components"]
    placements = layout["placements"]
    if (
        not isinstance(placements, list)
        or len(placements) != len(parts)
        or not placements
    ):
        raise ValueError("Assign one explicit footprint to every circuit component.")
    profiles = {part["id"]: registry[part["profile"]] for part in parts}
    seen = set()
    for item in placements:
        if not isinstance(item, dict) or set(item) != {
            "component",
            "footprint",
            "pads",
            "x_mm",
            "y_mm",
            "rotation_deg",
        }:
            raise ValueError("Invalid PCB placement fields.")
        identity = item["component"]
        if identity not in profiles or identity in seen:
            raise ValueError("PCB mappings need unique installed component identities.")
        seen.add(identity)
        footprint = item["footprint"]
        if (
            not isinstance(footprint, str)
            or len(footprint.split(":")) != 2
            or not all(NAME.fullmatch(v) for v in footprint.split(":"))
        ):
            raise ValueError("Choose an explicit installed library:footprint name.")
        pads = item["pads"]
        if (
            not isinstance(pads, dict)
            or set(pads) != set(profiles[identity]["pins"])
            or not all(isinstance(v, str) and NAME.fullmatch(v) for v in pads.values())
            or len(set(pads.values())) != len(pads)
        ):
            raise ValueError(
                "Every registered terminal requires a unique footprint pad mapping."
            )
        for key, limit in [
            ("x_mm", layout["width_mm"]),
            ("y_mm", layout["height_mm"]),
            ("rotation_deg", 360),
        ]:
            value = item[key]
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or not 0 <= value <= limit
            ):
                raise ValueError("PCB placement is outside its declared bounds.")
    graph = circuit.analyze(model, registry)
    # This adapter exports declared connectivity, not a verified electrical or routed board.
    return {
        "layout": deepcopy(layout),
        "nets": graph["nets"],
        "electrical_errors": graph["errors"],
        "electrical_warnings": graph["warnings"],
    }


def installed():
    candidate = os.environ.get("PARANODE_KICAD", "")
    cli = Path(candidate)
    if not candidate or not cli.is_absolute() or not cli.is_file():
        raise RuntimeError(
            "BLOCKED: configure an installed absolute PARANODE_KICAD executable."
        )
    python = cli.parent / ("python.exe" if os.name == "nt" else "python3")
    libraries = cli.parent.parent / "share/kicad/footprints"
    bundle = cli.resolve().parent.parent
    if (
        sys.platform == "darwin"
        and bundle.name == "Contents"
        and bundle.parent.suffix == ".app"
    ):
        python = bundle / "Frameworks/Python.framework/Versions/Current/bin/python3"
        libraries = bundle / "SharedSupport/footprints"
    if not python.is_file():
        raise RuntimeError(
            "BLOCKED: the KiCad Python runtime is unavailable; this host adapter requires pcbnew bindings."
        )
    return cli, python, libraries


def run(command, folder, accepted=(0,)):
    result = subprocess.run(
        [str(value) for value in command],
        cwd=folder,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=30,
        env=os.environ,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode not in accepted:
        raise RuntimeError(
            "KiCad operation failed: "
            + (result.stdout + result.stderr).decode("utf-8", errors="replace")[-2000:]
        )
    return result


def contents(path):
    if (
        not path.is_file()
        or path.is_symlink()
        or not 0 < path.stat().st_size <= MAX_ARTIFACT
    ):
        raise RuntimeError(
            "KiCad artifact missing or exceeds the configured size: " + path.name
        )
    return path.read_bytes()


def artifact(path):
    data = contents(path)
    return {
        "name": path.name,
        "encoding": "base64",
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "content": base64.b64encode(data).decode("ascii"),
    }


def worker(python, folder, board, request):
    source = folder / "mapping.json"
    source.write_text(json.dumps(request), encoding="utf-8")
    return json.loads(
        run(
            [python, "-I", Path(__file__).with_name("kicad_worker.py"), source, board],
            folder,
        ).stdout
    )


def mapping_hash(prepared):
    return project_core.digest({"layout": prepared["layout"], "nets": prepared["nets"]})


def validate_tracks(prepared, tracks):
    if not isinstance(tracks, list) or len(tracks) > MAX_TRACKS:
        raise ValueError("KiCad synchronization exceeds the supported track count.")
    allowed = {
        f"N{index}"
        for index, net in enumerate(prepared["nets"], 1)
        if len(net["terminals"]) > 1
    }
    width, height = (
        round(prepared["layout"][key] * 1e6) for key in ("width_mm", "height_mm")
    )
    for track in tracks:
        if not isinstance(track, dict) or set(track) != {
            "net",
            "layer",
            "start_nm",
            "end_nm",
            "width_nm",
        }:
            raise ValueError("A PCB track requires a net, layer, endpoints and width.")
        if not isinstance(track["net"], str) or track["net"] not in allowed:
            raise ValueError(
                "KiCad routing must use the existing connected circuit nets."
            )
        if (
            track["layer"] not in ("F.Cu", "B.Cu")
            or type(track["width_nm"]) is not int
            or not 0 < track["width_nm"] <= 2**31 - 1
        ):
            raise ValueError(
                "Use an outer copper layer and a positive KiCad track width."
            )
        if track["start_nm"] == track["end_nm"]:
            raise ValueError("Choose two distinct track endpoints.")
        for point in (track["start_nm"], track["end_nm"]):
            if (
                not isinstance(point, list)
                or len(point) != 2
                or any(type(value) is not int for value in point)
            ):
                raise ValueError(
                    "Track endpoints must be integer nanometer coordinates."
                )
            x, y = point
            if not (0 <= x <= width and 0 <= y <= height):
                raise ValueError("KiCad routing is outside the declared board outline.")


def append_track(model, registry, baseline, track):
    prepared = validate(model, registry, model["pcb"])
    digest = mapping_hash(prepared)
    if baseline.get("mapping_sha256") != digest:
        raise project_core.Conflict(
            "Generate a board from the current layout and nets before adding tracks."
        )
    linked = model["artifacts"].get("kicad_routing")
    if linked and linked["mapping_sha256"] != digest:
        raise project_core.Conflict("Clear stale linked routing before adding tracks.")
    tracks = linked["tracks"] if linked else []
    validate_tracks(prepared, [*tracks, track])
    start, end = sorted((track["start_nm"], track["end_nm"]))
    normalized = {**track, "start_nm": start, "end_nm": end}
    if normalized in tracks:
        raise ValueError("This track already exists.")
    return {
        "mapping_sha256": digest,
        "base_board_sha256": baseline["artifact"]["sha256"],
        "tracks": [*tracks, normalized],
    }


def synchronize(model, registry, baseline, edited_content):
    prepared = validate(model, registry, model["pcb"])
    if baseline.get("mapping_sha256") != mapping_hash(prepared):
        raise project_core.Conflict(
            "KiCad synchronization base no longer matches the canonical layout and nets."
        )
    _, python, _ = installed()
    if not isinstance(edited_content, str) or len(edited_content) > 4 * (
        (MAX_ARTIFACT + 2) // 3
    ):
        raise ValueError("Submit a bounded base64 KiCad board.")
    data = base64.b64decode(edited_content, validate=True)
    if not data.lstrip().startswith(b"(kicad_pcb") or len(data) > MAX_ARTIFACT:
        raise ValueError("Submit a native KiCad board within the configured size limit.")
    if not SLOT.acquire(False):
        raise RuntimeError("Another PCB operation is running.")
    try:
        with tempfile.TemporaryDirectory(prefix="paranode-pcb-sync-") as directory:
            folder = Path(directory)
            original, edited = (
                folder / name for name in ("baseline.kicad_pcb", "edited.kicad_pcb")
            )
            original.write_bytes(
                base64.b64decode(baseline["artifact"]["content"], validate=True)
            )
            edited.write_bytes(data)
            result = worker(
                python,
                folder,
                edited,
                {
                    "layout": prepared["layout"],
                    "comparison": [str(original), str(edited)],
                },
            )
            validate_tracks(prepared, result["tracks"])
    finally:
        SLOT.release()
    digest = hashlib.sha256(data).hexdigest()
    return {
        "mapping_sha256": mapping_hash(prepared),
        "base_board_sha256": baseline["artifact"]["sha256"],
        "external_board_sha256": digest,
        "native_board": {
            "name": "project.kicad_pcb", "encoding": "base64",
            "sha256": digest, "bytes": len(data),
            "content": base64.b64encode(data).decode("ascii"),
        },
        "tracks": result["tracks"],
    }


def read_artifact(item):
    data = base64.b64decode(item["content"], validate=True)
    if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise ValueError("KiCad native artifact failed integrity verification.")
    return data


def accept_native_document(model, registry, baseline, edited_content):
    prepared = validate(model, registry, model["pcb"])
    if baseline["mapping_sha256"] != mapping_hash(prepared):
        raise project_core.Conflict("KiCad document is based on a different shared circuit.")
    cli, python, _ = installed()
    if not isinstance(edited_content, str) or len(edited_content) > 4 * ((MAX_ARTIFACT + 2) // 3):
        raise ValueError("KiCad board exceeds the configured artifact size limit.")
    data = base64.b64decode(edited_content, validate=True)
    if len(data) > MAX_ARTIFACT:
        raise ValueError("KiCad board exceeds the configured artifact size limit.")
    with tempfile.TemporaryDirectory(prefix="paranode-kicad-document-") as directory:
        folder = Path(directory)
        board = folder / "project.kicad_pcb"
        board.write_bytes(data)
        for item in baseline["schematic_artifacts"]:
            (folder / item["name"]).write_bytes(read_artifact(item))
        original = folder / "baseline.kicad_pcb"
        original.write_bytes(read_artifact(baseline["artifact"]))
        contract = worker(python, folder, original, {"native_document": None})["connectivity"]
        details = worker(python, folder, board, {"native_document": contract})
        return {
            "mapping_sha256": mapping_hash(prepared),
            "board": artifact(board),
            "documents": baseline["schematic_artifacts"],
            "connectivity": contract,
            "drc": report(cli, folder, "drc", board),
            "tool": {"name": "KiCad pcbnew", "version": details["version"],
                     "executable_sha256": hashlib.sha256(cli.read_bytes()).hexdigest()},
        }


def report(cli, folder, kind, source):
    path = folder / (kind + ".json")
    command = [
        cli,
        "sch" if kind == "erc" else "pcb",
        kind,
        "--format",
        "json",
        "--severity-all",
        "--exit-code-violations",
        "--output",
        path,
        source,
    ]
    checked = run(command, folder, (0, 5))
    data = contents(path)
    native = json.loads(data)
    if kind == "drc":
        groups = [
            native.get(key)
            for key in ("violations", "unconnected_items", "schematic_parity")
        ]
    else:
        sheets = native.get("sheets")
        if not isinstance(sheets, list) or not sheets:
            raise RuntimeError("KiCad ERC report has no schematic sheets.")
        groups = [sheet.get("violations") for sheet in sheets]
    # KiCad 9's v1 reports omit ignored_checks. Other report versions must supply it.
    legacy_v1 = native.get(
        "$schema"
    ) == f"https://schemas.kicad.org/{kind}.v1.json" and str(
        native.get("kicad_version", "")
    ).startswith(
        "9."
    )
    ignored = native.get("ignored_checks", [] if legacy_v1 else None)
    if not all(isinstance(group, list) for group in [*groups, ignored]):
        raise RuntimeError("KiCad rule report has an unsupported structure.")
    return {
        "state": "violations" if checked.returncode or any(groups) else "passed",
        "exit_code": checked.returncode,
        "report": native,
        "report_sha256": hashlib.sha256(data).hexdigest(),
        ("board_sha256" if kind == "drc" else "schematic_sha256"): hashlib.sha256(
            contents(source)
        ).hexdigest(),
        "log": (checked.stdout + checked.stderr).decode("utf-8", errors="replace")[
            -4000:
        ],
    }


def project_files(folder, prepared, version):
    (folder / "project.kicad_pro").write_text("{}", encoding="utf-8")
    major = version.split(".")[0]
    libraries = sorted(
        {item["footprint"].split(":")[0] for item in prepared["layout"]["placements"]}
    )
    entries = [
        f'(lib (name "{name}")(type "KiCad")(uri "${{KICAD{major}_FOOTPRINT_DIR}}/{name}.pretty")'
        '(options "")(descr ""))'
        for name in libraries
    ]
    (folder / "fp-lib-table").write_text(
        "(fp_lib_table (version 7) " + " ".join(entries) + ")", encoding="utf-8"
    )


def fabrication(cli, folder, board, schematic):
    output = folder / "fabrication"
    output.mkdir()
    layers = (
        "F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts"
    )
    commands = [
        [
            cli,
            "pcb",
            "export",
            "gerbers",
            "--layers",
            layers,
            "--no-protel-ext",
            "-o",
            str(output) + os.sep,
            board,
        ],
        [
            cli,
            "pcb",
            "export",
            "drill",
            "--format",
            "excellon",
            "--excellon-separate-th",
            "-o",
            str(output) + os.sep,
            board,
        ],
        [
            cli,
            "pcb",
            "export",
            "pos",
            "--format",
            "csv",
            "--units",
            "mm",
            "-o",
            output / "placement.csv",
            board,
        ],
        [cli, "sch", "export", "bom", "-o", output / "bom.csv", schematic],
    ]
    for command in commands:
        run(command, folder)
    files = sorted(output.iterdir())
    if (
        len(list(output.glob("*.gbr"))) != 9
        or not list(output.glob("*.drl"))
        or not {"placement.csv", "bom.csv"} <= {file.name for file in files}
        or sum(file.stat().st_size for file in files) > MAX_ARTIFACT
    ):
        raise RuntimeError("KiCad did not emit the complete bounded fabrication set.")
    return [artifact(file) for file in files]


def execute(model, registry, run_drc=False, *, operation=None):
    if operation not in (None, "schematic", "fabrication"):
        raise ValueError("Unsupported KiCad operation.")
    prepared = validate(model, registry, model["pcb"])
    cli, python, libraries = installed()
    for item in prepared["layout"]["placements"]:
        library, name = item["footprint"].split(":")
        file = libraries / (library + ".pretty") / (name + ".kicad_mod")
        if not file.is_file() or file.is_symlink():
            raise ValueError(
                "Mapped footprint is not available in the installed KiCad library: "
                + item["footprint"]
            )
    if not SLOT.acquire(False):
        raise RuntimeError("Another PCB export is running; retry after it finishes.")
    try:
        with tempfile.TemporaryDirectory(prefix="paranode-pcb-") as directory:
            folder = Path(directory)
            board = folder / "project.kicad_pcb"
            digest = mapping_hash(prepared)
            composite = model["artifacts"].get("kicad_project")
            linked = model["artifacts"].get("kicad_routing")
            tracks = []
            if linked:
                if linked["mapping_sha256"] != digest:
                    raise project_core.Conflict(
                        "Linked KiCad routing is stale after a layout or net change."
                    )
                tracks = linked["tracks"]
                validate_tracks(prepared, tracks)
            if composite:
                if composite["mapping_sha256"] != digest:
                    raise project_core.Conflict("The native KiCad document requires reconciliation with the shared layout and nets.")
                board.write_bytes(read_artifact(composite["board"]))
                for item in composite["documents"]:
                    (folder / item["name"]).write_bytes(read_artifact(item))
                details = worker(python, folder, board, {"native_document": composite["connectivity"]})
            else:
                details = worker(
                    python, folder, board,
                    {**prepared, "libraries": str(libraries), "tracks": tracks},
                )
            if linked and (accepted := linked.get("native_board")):
                data = base64.b64decode(accepted["content"], validate=True)
                if (
                    len(data) != accepted["bytes"]
                    or len(data) > MAX_ARTIFACT
                    or hashlib.sha256(data).hexdigest() != accepted["sha256"]
                ):
                    raise ValueError("Accepted KiCad board failed integrity verification.")
                board.write_bytes(data)
            evidence = {
                "scope": "kicad-native-connectivity-export",
                "physical_verified": False,
                "manufacturing_ready": False,
                "routing": "NATIVE_GEOMETRY" if composite else "LINKED_TRACKS" if tracks else "NOT_ROUTED",
                "verified_tracks": tracks,
                "copper_pads": details["copper_pads"],
                "tool": {
                    "name": "KiCad pcbnew",
                    "version": details["version"],
                    "executable_sha256": hashlib.sha256(cli.read_bytes()).hexdigest(),
                },
                "mapping": prepared,
                "mapping_sha256": digest,
                "artifact": artifact(board),
                "verified_pad_nets": details["pad_nets"],
            }
            if (operation or run_drc) and not composite:
                project_files(folder, prepared, details["version"])
            if operation:
                if composite:
                    schematic = folder / "project.kicad_sch"
                else:
                    schematic, expected = kicad_schematic.write(folder, model, prepared)
                if not composite:
                    netlist = folder / "netlist.xml"
                    run(
                        [
                            cli,
                            "sch",
                            "export",
                            "netlist",
                            "--format",
                            "kicadxml",
                            "-o",
                            netlist,
                            schematic,
                        ],
                        folder,
                    )
                    contents(netlist)
                    kicad_schematic.verify(netlist, expected)
                evidence.update(
                    scope="kicad-schematic-erc",
                    erc=report(cli, folder, "erc", schematic),
                    schematic_artifacts=[
                        artifact(folder / name)
                        for name in (
                            "project.kicad_sch",
                            "project.kicad_pro",
                            "primitives.kicad_sym",
                            "sym-lib-table",
                            "fp-lib-table",
                            "netlist.xml",
                        )
                    ],
                )
            if run_drc or operation == "fabrication":
                evidence["drc"] = report(cli, folder, "drc", board)
                evidence["scope"] = "kicad-design-rule-check"
            if operation == "fabrication":
                if (
                    not (details.get("has_copper") if composite else tracks)
                    or prepared["electrical_errors"]
                    or any(
                        evidence[rule]["state"] != "passed" for rule in ("erc", "drc")
                    )
                ):
                    raise ValueError(
                        "Fabrication export requires linked routing, clear circuit validation, ERC and DRC."
                    )
                evidence.update(
                    scope="kicad-fabrication-export",
                    fabrication_artifacts=fabrication(cli, folder, board, schematic),
                )
            return evidence
    finally:
        SLOT.release()
