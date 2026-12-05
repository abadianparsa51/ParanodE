"""Validate and compile bounded ST7735 text and metric layouts."""

import json
import re
from .metrics import resources
from . import display_lvgl

DISPLAY = "st7735r-adafruit-358"
PANELS = {DISPLAY: (128, 160), "ssd1306-adafruit-326": (128, 64)}
FONTS = {"standard": (6, 7, 0), "bold": (7, 7, 1), "compact": (4, 5, 2)}
CHARACTERS = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:%-+/()=?"


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Display colors must use #RRGGBB.")
    r, g, b = (int(value[i : i + 2], 16) for i in (1, 3, 5))
    return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3


def validate(project, profiles):
    designs = project.get("displayDesigns", {})
    if not isinstance(designs, dict):
        raise ValueError("Display designs must be an object.")
    ids, metrics = resources(project["modules"], profiles, designs)
    bitmap_bytes = 0
    for module, design in designs.items():
        if (
            module not in PANELS
            or module not in project["modules"]
            or not isinstance(design, dict)
        ):
            raise ValueError("Install a supported display before designing a screen.")
        panel_width, panel_height = PANELS[module]
        renderer = design.get("renderer", "builtin")
        if renderer not in ("builtin", "lvgl"):
            raise ValueError("Choose the built-in or LVGL display renderer.")
        if renderer == "lvgl":
            panel_width, panel_height = display_lvgl.resolution(
                design, panel_width, panel_height
            )
        elif set(design) & {"resolution", "theme"}:
            raise ValueError(
                "Configurable resolution and themes require the LVGL renderer."
            )
        screens = design.get("screens")
        if not isinstance(screens, list) or not 1 <= len(screens) <= 4:
            raise ValueError("A display supports one to four screens.")
        active = design.get("active", 0)
        if type(active) is not int or not 0 <= active < len(screens):
            raise ValueError("Choose an existing display screen.")
        identities = set()
        for screen in screens:
            if (
                not isinstance(screen, dict)
                or not isinstance(screen.get("name"), str)
                or not 1 <= len(screen["name"]) <= 40
            ):
                raise ValueError("Each screen needs a name of up to 40 characters.")
            color(screen.get("background"))
            widgets = screen.get("widgets")
            if not isinstance(widgets, list) or len(widgets) > 12:
                raise ValueError("A screen supports up to 12 widgets.")
            for widget in widgets:
                if not isinstance(widget, dict):
                    raise ValueError("Invalid display widget.")
                identity = widget.get("id")
                if (
                    not isinstance(identity, str)
                    or not identity
                    or len(identity) > 64
                    or identity in identities
                ):
                    raise ValueError("Display widget identities must be unique.")
                identities.add(identity)
                x, y, scale = (widget.get(key) for key in ("x", "y", "scale"))
                if type(scale) is not int or scale not in (1, 2, 3):
                    raise ValueError("Display font scale must be 1, 2 or 3.")
                text = widget.get("text", "")
                if (
                    not isinstance(text, str)
                    or len(text) > 32
                    or any(c not in CHARACTERS for c in text)
                ):
                    raise ValueError(
                        "Display text supports up to 32 uppercase Latin letters, digits and common punctuation."
                    )
                kind = widget.get("type")
                font = widget.get("font", "standard")
                if not isinstance(font, str) or font not in FONTS:
                    raise ValueError("Choose a standard, bold or compact display font.")
                if kind in ("metric", "bar", "chart", "indicator", "button"):
                    decimals = widget.get("decimals", 2)
                    if type(decimals) is not int or not 0 <= decimals <= 7:
                        raise ValueError(
                            "Metric precision must be between zero and seven decimal places."
                        )
                    source = widget.get("source")
                    if (
                        not isinstance(source, str)
                        or source not in ids
                        or not metrics[source]["metric"]
                    ):
                        raise ValueError(
                            "A metric widget needs an installed sensor channel."
                        )
                    if kind in ("chart", "indicator", "button") and renderer != "lvgl":
                        raise ValueError(
                            "Charts, indicators and buttons require the LVGL renderer."
                        )
                    if kind == "button" and (
                        metrics[source]["metric"]["range"] != [0, 1]
                        or type(widget.get("target")) is not int
                        or not 0 <= widget["target"] < len(screens)
                    ):
                        raise ValueError(
                            "A display button needs a Boolean source and an existing destination screen."
                        )
                elif kind == "bitmap":
                    width, height, data = (
                        widget.get(key) for key in ("width", "height", "data")
                    )
                    image_format = widget.get("format", "mono")
                    if image_format not in ("mono", "rgb565"):
                        raise ValueError("Choose monochrome or RGB565 image data.")
                    expected = (
                        (
                            width * height * 2
                            if image_format == "rgb565"
                            else (width * height + 7) // 8
                        )
                        if type(width) is int and type(height) is int
                        else -1
                    )
                    if (
                        type(width) is not int
                        or type(height) is not int
                        or not 1 <= width <= 64
                        or not 1 <= height <= 64
                        or not isinstance(data, str)
                        or len(data) != expected * 2
                        or not re.fullmatch(r"[0-9a-fA-F]+", data)
                    ):
                        raise ValueError(
                            "Display images must contain valid pixel data of up to 64 × 64 pixels."
                        )
                    bitmap_bytes += len(data) // 2
                    if bitmap_bytes > 8192:
                        raise ValueError(
                            "Display image data exceeds the 8 KiB project limit."
                        )
                elif kind not in ("text", "rect", "line", "ellipse"):
                    raise ValueError(
                        "Choose a text, metric, image or drawing display widget."
                    )
                if renderer == "lvgl" and kind == "ellipse":
                    raise ValueError("Use the built-in renderer for ellipse widgets.")
                bounded = (
                    "bitmap",
                    "rect",
                    "line",
                    "ellipse",
                    "bar",
                    "chart",
                    "indicator",
                    "button",
                )
                if kind in bounded[1:]:
                    if (
                        type(widget.get("width")) is not int
                        or type(widget.get("height")) is not int
                        or not 1 <= widget["width"] <= panel_width
                        or not 1 <= widget["height"] <= panel_height
                        or type(widget.get("filled", False)) is not bool
                        or scale != 1
                    ):
                        raise ValueError(
                            "Drawing widgets need bounded dimensions, a Boolean fill and scale 1."
                        )
                required_height = (
                    widget["height"]
                    if kind in bounded
                    else (14 if renderer == "lvgl" else FONTS[font][1])
                )
                if (
                    type(x) is not int
                    or type(y) is not int
                    or not 0 <= x < panel_width
                    or not 0 <= y <= panel_height - required_height * scale
                ):
                    raise ValueError(
                        f"A display widget must fit within {panel_width} × {panel_height} pixels."
                    )
                if kind in bounded and x + widget["width"] * scale > panel_width:
                    raise ValueError("Display image extends beyond the screen width.")
                if (
                    kind == "text"
                    and x + len(text) * FONTS[font][0] * scale > panel_width
                ):
                    raise ValueError("Display text extends beyond the screen width.")
                color(widget.get("color"))
                if renderer == "lvgl":
                    display_lvgl.validate_widget(widget, panel_width)
    return designs


def compile_designs(project, profiles):
    designs = validate(project, profiles)
    if not designs:
        return "", ""
    ids, expanded = resources(project["modules"], profiles, designs)
    functions, calls = [], []
    for module, design in designs.items():
        namespace = module.replace("-", "_")
        if design.get("renderer") == "lvgl":
            functions.append(
                display_lvgl.compile_panel(
                    module, namespace, design, PANELS[module], ids, expanded
                )
            )
            calls.append(f"update_{namespace}();")
            continue
        bodies = []
        for screen_index, screen in enumerate(design["screens"]):
            body = [
                f"case {screen_index}: {{",
                f"{namespace}::fillScreen({color(screen['background'])});",
            ]
            body.extend(compile_widgets(screen, ids, namespace, expanded))
            body.append("break; }")
            bodies.extend(body)
        function = (
            f"void update_{namespace}() {{\n"
            "    static unsigned long renderedAt = 0;\n"
            f"    if (!{namespace}::available || {namespace}::waking || {namespace}::sleeping || "
            f"{namespace}::blanked || {namespace}::brightness == 0 || millis() - renderedAt < 250) return;\n"
            "    renderedAt = millis();\n"
            f"    const int screen = {namespace}::screenSelection < 0 ? {design.get('active', 0)} : {namespace}::screenSelection;\n"
            "    switch (screen) {\n    "
            + "\n    ".join(bodies)
            + "\n    }\n"
            + (f"    {namespace}::flush();\n" if module.startswith("ssd1306") else "")
            + "}\n"
        )
        functions.append(function)
        calls.append(f"update_{namespace}();")
    hook = ""
    if any(design.get("renderer") == "lvgl" for design in designs.values()):
        hook = (
            "static const bool ready = [] { lv_init(); lv_tick_set_cb([]() -> uint32_t { return millis(); }); "
            "return true; }(); (void)ready; "
        )
        calls.append("lv_timer_handler();")
    return (
        "\n".join(functions)
        + "\nvoid updateDisplays() { "
        + hook
        + " ".join(calls)
        + " }\n",
        "updateDisplays();",
    )


def compile_widgets(screen, ids, namespace, profiles):
    body = []
    for index, widget in enumerate(screen["widgets"]):
        kind = widget["type"]
        if kind in ("rect", "line", "ellipse", "bar"):
            x, y, w, h = (widget[key] for key in ("x", "y", "width", "height"))
            pixel = color(widget["color"])
            if kind == "bar":
                driver = ids.index(widget["source"])
                low, high = profiles[widget["source"]]["metric"]["range"]
                body.append(
                    f"{namespace}::drawRect({x}, {y}, {w}, {h}, {pixel}, false);"
                )
                body.append(
                    f"if (isfinite(readings[{driver}])) {namespace}::rectangle({x}, {y}, int({w} * fminf(1, fmaxf(0, (readings[{driver}] - {float(low)!r}f) / {float(high-low)!r}f))), {h}, {pixel});"
                )
            else:
                fn = {"rect": "drawRect", "line": "drawLine", "ellipse": "drawEllipse"}[
                    kind
                ]
                extra = (
                    ""
                    if kind == "line"
                    else ", " + str(widget.get("filled", False)).lower()
                )
                body.append(f"{namespace}::{fn}({x}, {y}, {w}, {h}, {pixel}{extra});")
            continue
        if widget["type"] == "bitmap":
            data = bytes.fromhex(widget["data"])
            if widget.get("format") == "rgb565":
                values = ", ".join(
                    f"0x{int.from_bytes(data[i:i + 2], 'big'):04x}"
                    for i in range(0, len(data), 2)
                )
                body.append(f"static const uint16_t bitmap{index}[] = {{{values}}};")
                body.append(
                    f"{namespace}::drawImage(bitmap{index}, {widget['x']}, {widget['y']}, "
                    f"{widget['width']}, {widget['height']}, {widget['scale']});"
                )
            else:
                values = ", ".join(f"0x{value:02x}" for value in data)
                body.append(f"static const uint8_t bitmap{index}[] = {{{values}}};")
                body.append(
                    f"{namespace}::drawBitmap(bitmap{index}, {widget['x']}, {widget['y']}, "
                    f"{widget['width']}, {widget['height']}, {color(widget['color'])}, {widget['scale']});"
                )
            continue
        if widget["type"] == "text":
            expression = json.dumps(widget.get("text", ""))
        else:
            prefix = json.dumps(widget.get("text", ""))
            driver = ids.index(widget["source"])
            body.extend(
                [
                    f"char text{index}[64];",
                    f'if (isfinite(readings[{driver}])) snprintf(text{index}, sizeof(text{index}), "%s%.*f", {prefix}, {widget.get("decimals", 2)}, readings[{driver}]);',
                    f'else snprintf(text{index}, sizeof(text{index}), "%s?", {prefix});',
                ]
            )
            expression = f"text{index}"
        body.append(
            f"{namespace}::drawText({expression}, {widget['x']}, {widget['y']}, {color(widget['color'])}, {widget['scale']}, {FONTS[widget.get('font', 'standard')][2]});"
        )
    return body


def live_preview(project, profiles, checks, device, samples, connected, now):
    matched = bool(
        connected
        and device
        and not checks["errors"]
        and device.get("topology") == checks["revisions"].get("topology")
        and device.get("revision") == checks["revisions"].get("scenario")
    )
    ids, profiles = resources(
        project.get("modules", []), profiles, project.get("displayDesigns")
    )
    values = {}
    for key in ids:
        if not profiles[key]["metric"]:
            continue
        sample = samples.get(key)
        values[key] = (
            sample["value"]
            if matched
            and sample
            and sample["state"] == "reported"
            and 0 <= now - sample["at"] <= 3500
            else None
        )
    return {"matched": matched, "values": values}
