import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

from .allocation import assign_pins
from .metrics import resources
from . import display, display_lvgl, geospatial
from .hardware_config import resolve_settings
from .package_sdk import load_profiles
from .scenario import compile_plan, simulate

ROOT = Path(__file__).resolve().parent
PLATFORM = "espressif32@6.10.0"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


BOARDS, MODULES = load_profiles()
PINOUTS = read_json(ROOT / "pinouts.json")
ADC_PINS = read_json(ROOT / "adc-pins.json")
I2C_ADDRESSES = read_json(ROOT / "i2c-addresses.json")
POWER_RAILS = ("5V", "3V3", "GPIO 3V3", "External 5V", "Onboard")

CATALOG = {
    "boards": [
        {
            **board,
            "pinout": PINOUTS.get(board["id"]),
            "pins": {
                pin: modes + ["adc"] if int(pin) in ADC_PINS[board["id"]] else modes
                for pin, modes in board["pins"].items()
            },
        }
        for board in BOARDS.values()
    ],
    "modules": list(MODULES.values()),
    "templates": read_json(ROOT / "templates.json"),
}


def new_project(template=None):
    item = deepcopy(
        next((item for item in CATALOG["templates"] if item["id"] == template), None)
    )
    return {
        "schema": 1,
        "name": item["name"] if item else "Untitled Project",
        "board": item["board"] if item else "esp32-devkit",
        "modules": item["modules"] if item else [],
        "wiring": item.get("wiring", {}) if item else {},
        "confirmations": [],
        "rules": item["rules"] if item else [],
        "interval": 200,
        **(
            {"displayDesigns": item["displayDesigns"]}
            if item and "displayDesigns" in item
            else {}
        ),
    }


def pin_candidates(board, module_id, signal, manual=False):
    if signal["mode"] == "adc":
        return [pin for pin in board["order"] if pin in ADC_PINS[board["id"]]]
    options = [
        pin for pin in board["order"] if signal["mode"] in board["pins"][str(pin)]
    ]
    if manual:
        options.extend(
            int(pin)
            for pin, profile in board.get("manualPins", {}).items()
            if profile["module"] == module_id and profile["mode"] == signal["mode"]
        )
    return options


def validate(project):
    errors, notices, pending, connections = [], [], [], []
    if not isinstance(project, dict):
        raise ValueError("Expected a project object.")
    if project.get("engineeringCircuit"):
        from .circuit_lowering import lower

        try:
            project, native_checks = lower(project, BOARDS, MODULES)
            notices.extend(item["message"] for item in native_checks["warnings"])
        except (ValueError, KeyError, TypeError) as error:
            errors.append(
                "Native circuit connectivity requires a verified firmware net-to-pin adapter: "
                + str(error)
            )
    if type(project.get("schema")) is not int or project["schema"] != 1:
        errors.append("Unsupported project schema.")
    name = project.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        errors.append("Enter a project name between 1 and 80 characters.")
    board_id = project.get("board")
    board = BOARDS.get(board_id) if isinstance(board_id, str) else None
    if not board:
        errors.append("Select a board from the catalog.")
    modules = project.get("modules")
    if not isinstance(modules, list) or any(
        not isinstance(item, str) or item not in MODULES for item in modules
    ):
        errors.append("The project includes an unsupported module.")
        modules = []
    elif len(modules) != len(set(modules)):
        errors.append("Only one instance per module profile can be installed.")
        modules = list(dict.fromkeys(modules))
    wiring = project.get("wiring", {})
    disconnected = project.get("disconnected", [])
    if not isinstance(disconnected, list) or any(
        not isinstance(key, str) for key in disconnected
    ):
        errors.append("Disconnected signals must be a list of signal identifiers.")
        disconnected = []
    disconnected = set(disconnected)
    confirmations = project.get("confirmations", [])
    if not isinstance(wiring, dict) or not isinstance(confirmations, list):
        errors.append("Wiring settings are invalid.")
        wiring, confirmations = {}, []
    locked_packages = project.get("packageLock")
    selected_lock = package_lock(board_id, modules) if board else None
    if locked_packages is not None and locked_packages != selected_lock:
        errors.append(
            "The installed hardware package revisions differ from the project lock. Review and relock packages."
        )
    settings, setting_errors = resolve_settings(project, modules, MODULES)
    errors.extend(setting_errors)
    try:
        display.validate({**project, "modules": modules}, MODULES)
        geospatial.validate(project.get("gpsConfiguration", {}))
        if (
            project.get("gpsConfiguration", {}).get("polygon")
            and "neo-6m" not in modules
        ):
            errors.append(
                "Install NEO-6M before configuring a firmware geofence polygon."
            )
    except ValueError as error:
        errors.append(str(error))
    bom = {}
    addresses = {}
    rail_loads = dict.fromkeys(POWER_RAILS, 0)
    limits = project.get("powerLimits", {})
    if not isinstance(limits, dict) or any(
        rail not in POWER_RAILS or type(value) is not int or not 1 <= value <= 100_000
        for rail, value in limits.items()
    ):
        errors.append("Rail limits must be positive whole numbers in mA.")
        limits = {}

    if board:
        used = {}
        assigned = {}
        requests = []
        bus_current = 0
        pwm_count = 0
        uart_owners = {}
        for module_id in modules:
            module = MODULES[module_id]
            if module["board"] and module["board"] != board_id:
                errors.append(
                    f"{module['name']} requires {BOARDS[module['board']]['name']}."
                )
                continue
            if not module["external"]:
                bus_current += module["current"]
            else:
                key = f"{module_id}.power"
                pending.append(
                    {
                        "key": key,
                        "text": module["notes"],
                        "confirmed": key in confirmations,
                    }
                )
            rail = (
                "Onboard"
                if module["board"]
                else (
                    "External 5V"
                    if module["external"]
                    else ("5V" if module["voltage"] == 5 else "3V3")
                )
            )
            rail_loads[rail] += module["current"]
            address = module.get("i2cAddress", I2C_ADDRESSES.get(module_id))
            if address is not None:
                if address in addresses:
                    errors.append(
                        f"I²C address 0x{address:02x} is used by {addresses[address]} and {module_id}."
                    )
                addresses[address] = module_id
            uart = module.get("reservedUart")
            if uart is not None:
                if uart in uart_owners:
                    errors.append(
                        f"UART{uart} is reserved by both {uart_owners[uart]} and {module_id}."
                    )
                uart_owners[uart] = module_id
            for signal in module["signals"]:
                requests.append((module_id, signal))
                pwm_count += int(signal["mode"] == "pwm")
                bus_current += signal.get("currentMa", 0)
                rail_loads["GPIO 3V3"] += signal.get("currentMa", 0)
            pwm_count += module.get("reservedPwm", 0)
            for item in module.get("bom", [{"name": module["name"], "quantity": 1}]):
                bom[item["name"]] = bom.get(item["name"], 0) + item["quantity"]
        if bus_current > board["budget"]:
            errors.append(
                f"Estimated board rail load {bus_current} mA exceeds the {board['budget']} mA project budget."
            )
        if pwm_count > board["pwm"]:
            errors.append(
                "The project needs more PWM channels than the board profile allows."
            )
        groups = {
            f"{module_id}.{signal['name']}": (
                f"i2c.{signal['name']}"
                if signal["mode"] == "i2c" and signal["name"] in ("SDA", "SCL")
                else f"{module_id}.{signal['name']}"
            )
            for module_id, signal in requests
        }
        if disconnected - groups.keys():
            errors.append(
                "A disconnected signal does not belong to an installed module."
            )
        # Reserve manual pins before assigning automatic connections.
        for module_id, signal in requests:
            key = f"{module_id}.{signal['name']}"
            group = groups[key]
            pin = wiring.get(key)
            if pin is None or key in disconnected:
                continue
            if type(pin) is not int or pin not in pin_candidates(
                board, module_id, signal, manual=True
            ):
                reason = board["pins"].get(str(pin))
                detail = f" ({reason})" if isinstance(reason, str) else ""
                errors.append(f"{key} cannot use GPIO {pin}{detail}.")
            elif group in assigned and assigned[group] != pin:
                errors.append(
                    f"{key} must use GPIO {assigned[group]} on the shared {group} line."
                )
            elif pin in used and used[pin] != group:
                errors.append(f"GPIO {pin} is assigned to both {used[pin]} and {key}.")
            else:
                assigned[group] = pin
                used[pin] = group
                manual_only = board.get("manualPins", {}).get(str(pin))
                if manual_only:
                    guard = f"{board['id']}.gpio{pin}"
                    pending.append(
                        {
                            "key": guard,
                            "confirmed": guard in confirmations,
                            "text": manual_only["note"],
                        }
                    )
        options = {}
        for module_id, signal in requests:
            key = f"{module_id}.{signal['name']}"
            if (
                key in disconnected
                or wiring.get(key) is not None
                or groups[key] in assigned
            ):
                continue
            candidates = pin_candidates(board, module_id, signal)
            group = groups[key]
            options[group] = [
                pin for pin in options.get(group, candidates) if pin in candidates
            ]
        assigned = assign_pins(options, assigned)
        for key in options:
            if key not in assigned:
                errors.append(
                    f"No available GPIO for {key}. Review GPIO locks or remove a module."
                )
        for module_id, signal in requests:
            key = f"{module_id}.{signal['name']}"
            if key in disconnected:
                errors.append(
                    f"{key} is disconnected. Assign a compatible GPIO before deployment."
                )
            mitigation = signal.get("mitigation")
            if mitigation:
                guard = signal.get("confirmationKey", key)
                if module_id in settings:
                    guard += f".{digest(settings[module_id])}"
                pending.append(
                    {
                        "key": guard,
                        "text": mitigation,
                        "confirmed": guard in confirmations,
                    }
                )
            elif signal["voltage"] > 3.3:
                errors.append(f"{key} is incompatible with 3.3 V GPIO.")
            connections.append(
                {
                    "module": module_id,
                    "key": key,
                    "name": signal["name"],
                    "mode": signal["mode"],
                    "gpio": None if key in disconnected else assigned.get(groups[key]),
                    "options": pin_candidates(board, module_id, signal, manual=True),
                    "adapter": signal.get("adapter")
                    or (
                        ("Level shift" if signal["mode"] == "in" else "Driver")
                        if mitigation
                        else None
                    ),
                }
            )
        for module_id in modules:
            module = MODULES[module_id]
            if module["board"]:
                continue
            if "rails" in module:
                connections.extend(
                    {"module": module_id, **rail} for rail in module["rails"]
                )
                continue
            rail = (
                "External 5V"
                if module["external"]
                else ("5V" if module["voltage"] == 5 else "3V3")
            )
            connections.extend(
                [
                    {"module": module_id, "name": "VCC", "mode": "power", "rail": rail},
                    {
                        "module": module_id,
                        "name": "GND",
                        "mode": "ground",
                        "rail": "GND",
                    },
                ]
            )
        if board.get("camera"):
            notices.append(
                "GPIO 13 and 14 are available only with the microSD slot unused."
            )
        if board.get("native"):
            notices.append(
                "This profile assumes a 4 MB ESP32-S3 Super Mini and native USB on GPIO 19/20."
            )
    else:
        bus_current = 0

    if addresses:
        pending.append(
            {
                "key": "i2c.pullups.3v3",
                "confirmed": "i2c.pullups.3v3" in confirmations,
                "text": "Check that the shared SDA and SCL pull-ups connect to 3.3 V and that the module address straps match this diagram.",
            }
        )
    for rail, limit in limits.items():
        if rail_loads[rail] > limit:
            errors.append(
                f"{rail} estimate of {rail_loads[rail]} mA exceeds its declared {limit} mA limit."
            )

    plan, scenario_errors = compile_plan(project, modules, MODULES)
    errors.extend(scenario_errors)
    return {
        "errors": errors,
        "notices": notices,
        "confirmations": pending,
        "connections": connections,
        "current": bus_current,
        "budget": board["budget"] if board else 0,
        "bom": [{"name": name, "quantity": count} for name, count in bom.items()],
        "packageLock": selected_lock,
        "plan": plan.document() if plan else None,
        "hardwareSettings": settings,
        "rails": [
            {"name": rail, "current": load, "limit": limits.get(rail)}
            for rail, load in rail_loads.items()
            if load or rail in limits
        ],
        "i2c": [
            {"module": module, "address": f"0x{address:02x}"}
            for address, module in sorted(addresses.items())
        ],
        "revisions": {
            "layout": digest(project.get("layout", {})),
            **(
                runtime_revisions(
                    modules,
                    connections,
                    selected_lock,
                    plan,
                    settings,
                    project.get("displayDesigns"),
                    project.get("gpsConfiguration", {}).get("polygon"),
                    platform=board.get("platform", PLATFORM),
                )
                if not errors
                else {}
            ),
        },
        "deployable": not errors and all(item["confirmed"] for item in pending),
    }


def digest(data):
    return content_digest(data)[:16]


def content_digest(data):
    return hashlib.sha256(
        json.dumps(data, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def driver_source(name):
    folder = ROOT / "modules" / name
    source = (folder / MODULES[name]["driver"]).read_text(encoding="utf-8")
    if name == "neo-6m":
        source = source.replace(
            '#include "nmea.inc"', (folder / "nmea.inc").read_text(encoding="utf-8")
        )
    if name in display.PANELS:
        source = source.replace(
            '#include "font.inc"',
            (folder / "font.inc")
            .read_text(encoding="utf-8")
            .replace(
                '#include "../../display-font.inc"',
                (ROOT / "display-font.inc").read_text(encoding="utf-8"),
            ),
        )
    source = source.replace(
        '#include "../../button-events.inc"',
        (ROOT / "button-events.inc").read_text(encoding="utf-8"),
    )
    return source


def package_lock(board, modules):
    return {
        "board": {"id": board, "sha256": content_digest(BOARDS[board])},
        "modules": {
            name: {
                "version": MODULES[name]["version"],
                "sha256": content_digest([MODULES[name], driver_source(name)]),
            }
            for name in sorted(modules)
        },
    }


def simulate_project(project, duration, inputs):
    result = validate(project)
    if result["errors"]:
        raise ValueError(" ".join(result["errors"]))
    plan, _ = compile_plan(project, project["modules"], MODULES)
    return simulate(
        plan,
        MODULES,
        project["modules"],
        duration,
        inputs,
        project.get("displayDesigns"),
    )


def runtime_revisions(
    modules,
    connections,
    lock,
    plan,
    settings=None,
    designs=None,
    polygon=None,
    platform=PLATFORM,
):
    gpio = {item["key"]: item["gpio"] for item in connections if "gpio" in item}

    inputs = [
        platform,
        lock,
        gpio,
        (ROOT / "runtime.cpp").read_text(encoding="utf-8"),
        (ROOT / "runtime-reset.inc").read_text(encoding="utf-8"),
        (ROOT / "runtime-scenario.inc").read_text(encoding="utf-8"),
    ]
    if settings:
        inputs.append(settings)
    if designs:
        inputs.append(designs)
        if any(design.get("renderer") == "lvgl" for design in designs.values()):
            inputs.append((ROOT / "display_lvgl.py").read_text(encoding="utf-8-sig"))
    if polygon:
        inputs.extend([polygon, (ROOT / "gps-polygon.inc").read_text(encoding="utf-8")])
    return {
        "topology": digest(inputs),
        "scenario": digest(plan.arguments(resources(modules, MODULES, designs)[0])),
    }


def reconnect(project, key, pin, disconnect=False):
    if not isinstance(key, str):
        raise ValueError("Select a GPIO signal to reconnect.")
    checks = validate(project)
    connection = next(
        (wire for wire in checks["connections"] if wire.get("key") == key), None
    )
    if type(disconnect) is not bool or disconnect and pin is not None:
        raise ValueError("Choose a GPIO assignment or disconnect the signal.")
    if not connection or (
        pin is not None and (type(pin) is not int or pin not in connection["options"])
    ):
        raise ValueError("This GPIO is incompatible with the selected signal.")
    if pin is not None:
        for wire in checks["connections"]:
            shared_line = (
                connection["mode"] == wire["mode"] == "i2c"
                and connection["name"] == wire["name"]
            )
            if wire.get("gpio") == pin and wire.get("key") != key and not shared_line:
                raise ValueError(f"GPIO {pin} is already assigned to {wire['key']}.")
    wiring = dict(project.get("wiring", {}))
    open_signals = project.get("disconnected", [])
    if not isinstance(open_signals, list) or any(
        not isinstance(item, str) for item in open_signals
    ):
        raise ValueError("Disconnected signals must be a list of signal identifiers.")
    disconnected = [item for item in open_signals if item != key]
    if disconnect:
        disconnected.append(key)
    if pin is None:
        wiring.pop(key, None)
    else:
        wiring[key] = pin
    draft = {**project, "wiring": wiring, "disconnected": disconnected}
    updated = validate(draft)
    problems = [
        error
        for error in updated["errors"]
        if error not in checks["errors"]
        or "cannot use" in error
        or "shared i2c." in error
    ]
    if problems and not disconnect:
        raise ValueError(" ".join(problems))
    prior_gpio = {
        wire["key"]: wire["gpio"] for wire in checks["connections"] if "key" in wire
    }
    next_gpio = {
        wire["key"]: wire["gpio"] for wire in updated["connections"] if "key" in wire
    }
    if prior_gpio != next_gpio or disconnect:
        draft["confirmations"] = []
        updated = validate(draft)
    return {
        "wiring": wiring,
        "disconnected": disconnected,
        "confirmations": draft.get("confirmations", []),
        "validation": updated,
    }


def firmware(project, source_options=None):
    source_options = source_options or {}
    result = validate(project)
    if result["errors"]:
        raise ValueError(" ".join(result["errors"]))
    ids = sorted(project["modules"])
    board = BOARDS[project["board"]]
    selected_platform = board.get("platform", PLATFORM)
    gpio = {
        item["key"]: item["gpio"] for item in result["connections"] if "gpio" in item
    }
    topology = result["revisions"]["topology"]
    plan, _ = compile_plan(project, ids, MODULES)
    resource_ids, resource_profiles = resources(
        ids, MODULES, project.get("displayDesigns")
    )
    config = plan.arguments(resource_ids)
    revision = result["revisions"]["scenario"]
    command = f"CONFIG {topology} {revision} " + " ".join(config)
    drivers, table = [], []
    channel = sum(MODULES[name].get("reservedPwm", 0) for name in ids)
    headers = sorted(
        {header for name in ids for header in MODULES[name].get("headers", [])}
    )
    lvgl = any(
        design.get("renderer") == "lvgl"
        for design in project.get("displayDesigns", {}).values()
    )
    if lvgl:
        headers.append("lvgl.h")
    polygon = project.get("gpsConfiguration", {}).get("polygon")
    for name in ids:
        module = MODULES[name]
        namespace = name.replace("-", "_")
        definitions = []
        configured = result["hardwareSettings"].get(name, {})
        for key, item in module.get("settings", {}).items():
            definitions.append(
                f"constexpr int {item['constant']} = {configured.get(key, item['default'])};"
            )
        for signal in module["signals"]:
            identifier = {"SDA": "SDA_PIN", "SCL": "SCL_PIN"}.get(
                signal["name"], signal["name"]
            )
            if not re.fullmatch(r"[A-Z][A-Z0-9_]*", identifier):
                raise ValueError("Invalid signal identifier in module manifest.")
            definitions.append(
                f"constexpr int {identifier} = {gpio[name + '.' + signal['name']]};"
            )
        if any(signal["mode"] == "pwm" for signal in module["signals"]):
            definitions.append(f"constexpr int CHANNEL = {channel};")
            channel += 1
        if "reservedUart" in module:
            definitions.append(f"constexpr int UART_NUMBER = {module['reservedUart']};")
        part = driver_source(name)
        if name == "neo-6m" and polygon:
            vertices = geospatial.polygon(polygon)
            points = ", ".join(f"{{{lat!r}, {lon!r}}}" for lat, lon in vertices)
            definitions.extend(
                [
                    f"constexpr unsigned FENCE_SIZE = {len(vertices)};",
                    f"constexpr double FENCE_VERTICES[FENCE_SIZE][2] = {{{points}}};",
                ]
            )
            part += "\n" + (ROOT / "gps-polygon.inc").read_text(encoding="utf-8")
        drivers.append(
            f"namespace {namespace} {{\n" + "\n".join(definitions) + "\n" + part + "\n}"
        )
        callbacks = [f"{namespace}::init"]
        callbacks.append(f"{namespace}::read" if module["metric"] else "nullptr")
        callbacks.extend(
            [
                f"{namespace}::{fn}" if module["action"] else "nullptr"
                for fn in ("drive", "status")
            ]
        )
        callbacks.extend(
            f"{float(bound)!r}f"
            for capability in ("metric", "action")
            for bound in (module[capability]["range"] if module[capability] else (0, 0))
        )
        metric = module["metric"]
        limit = (
            min(100, (metric["range"][1] - metric["range"][0]) / 4)
            if metric and metric["unit"]
            else 0
        )
        callbacks.append(f"{float(limit)!r}f")
        callbacks.append(str(bool((module["action"] or {}).get("integer"))).lower())
        table.append('    {"' + name + '", ' + ", ".join(callbacks) + "},")
    for name in ids:
        namespace = name.replace("-", "_")
        for key, metric in sorted(MODULES[name].get("metrics", {}).items()):
            low, high = metric["range"]
            reader = (
                "polygon_geofence"
                if name == "neo-6m" and key == "geofence" and polygon
                else key
            )
            table.append(
                f'    {{"{name}.{key}", nullptr, {namespace}::read_{reader}, nullptr, nullptr, '
                f"{float(low)!r}f, {float(high)!r}f, 0, 0, 0}},"
            )
        for key in sorted(MODULES[name].get("actions", {})):
            identifier = f"{name}.{key}"
            if identifier not in resource_ids:
                continue
            low, high = resource_profiles[identifier]["action"]["range"]
            table.append(
                f'    {{"{identifier}", nullptr, nullptr, {namespace}::drive_{key}, '
                f"{namespace}::status_{key}, 0, 0, {float(low)!r}f, {float(high)!r}f, 0, "
                f'{str(bool(resource_profiles[identifier]["action"].get("integer"))).lower()}}},'
            )
    source = (ROOT / "runtime.cpp").read_text(encoding="utf-8")
    display_functions, display_update = display.compile_designs(project, MODULES)
    for key, value in {
        "SOURCE_MODE": source_options.get("mode", "no-code"),
        "USER_API": source_options.get("api", ""),
        "USER_SETUP": source_options.get("setup", ""),
        "USER_LOOP": source_options.get("loop", ""),
        "USER_OUTPUTS": source_options.get("outputs", ""),
        "RESET_FUNCTIONS": (ROOT / "runtime-reset.inc").read_text(encoding="utf-8"),
        "SCENARIO_RUNTIME": (ROOT / "runtime-scenario.inc").read_text(encoding="utf-8"),
        "INCLUDES": "\n".join(f"#include <{header}>" for header in headers),
        "DRIVERS": "\n\n".join(drivers),
        "DRIVER_TABLE": "\n".join(table),
        "TOPOLOGY": topology,
        "CONFIG": command,
        "BENCH_LED": str(ids.index("led")) if "led" in ids else "-1",
        "GPS_TELEMETRY": "neo_6m::telemetry();" if "neo-6m" in ids else "",
        "DISPLAY_FUNCTIONS": display_functions,
        "DISPLAY_UPDATE": display_update,
    }.items():
        source = source.replace(f"@{key}@", value)

        selected_platform = board.get("platform", PLATFORM)

    ini = (
        f"[env:paos]\n"
        f"platform = {selected_platform}\n"
        f"board = {board['pio']}\n"
        "framework = arduino\n"
        "monitor_speed = 115200\n"
        "build_flags = -fdebug-prefix-map=$PROJECT_DIR=/paos-src"
    )

    if board.get("native"):
        ini += " -DARDUINO_USB_CDC_ON_BOOT=1"

    ini += "\n"

    flash_size = board.get("flash")

    if flash_size:
        ini += f"board_upload.flash_size = " f"{flash_size.replace(' ', '')}\n"

    if board.get("camera"):
        ini += "board_build.partitions = huge_app.csv\n"

    elif board.get("native") and board["id"] != "esp32-c6-devkitc-1":
        ini += "board_build.partitions = default.csv\n"

    if lvgl:
        ini = ini.replace(
            "build_flags = ", f"build_flags = {display_lvgl.BUILD_FLAGS} "
        )
        ini += f"lib_deps = {display_lvgl.PACKAGE}\n"

    source_identity = content_digest([source, ini, source_options.get("identity")])

    source = source.replace("@SOURCE_ID@", source_identity)

    return {
        "source_mode": source_options.get("mode", "no-code"),
        "source_identity": source_identity,
        "topology": topology,
        "revision": revision,
        "command": command,
        "source": source,
        "ini": ini,
        "plan": plan.document(),
        "packages": result["packageLock"],
        "platform": selected_platform,
    }


def write_firmware(project, path, generated=None):
    generated = generated or firmware(project)
    (path / "src").mkdir(parents=True, exist_ok=True)
    for target, content in (
        ("src/main.cpp", generated["source"]),
        ("platformio.ini", generated["ini"]),
    ):
        file = path / target
        if not file.is_file() or file.read_text(encoding="utf-8") != content:
            file.write_text(content, encoding="utf-8")
    return generated
