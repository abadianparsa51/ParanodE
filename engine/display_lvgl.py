"""Lower validated UPM display layouts to LVGL 9 panel code."""

import json

PACKAGE = "lvgl/lvgl@9.2.2"
BUILD_FLAGS = "-DLV_CONF_SKIP -DLV_COLOR_DEPTH=16 -DLV_FONT_MONTSERRAT_10=1 -DLV_FONT_MONTSERRAT_20=1 -DLV_FONT_MONTSERRAT_28=1"


def resolution(design, width, height):
    size = design.get("resolution", [width, height])
    if (
        not isinstance(size, list)
        or len(size) != 2
        or any(type(v) is not int for v in size)
        or not 16 <= size[0] <= width
        or not 16 <= size[1] <= height
    ):
        raise ValueError(f"LVGL resolution must fit the {width} × {height} panel.")
    if design.get("theme", "default") not in ("default", "flat"):
        raise ValueError("Choose the default or flat LVGL theme.")
    return size


def validate_widget(widget, width):
    if widget["type"] in ("text", "metric"):
        space = width - widget["x"]
        if space < 8:
            raise ValueError(
                "LVGL labels require at least eight pixels of available width."
            )


def hex_color(value):
    return f"lv_color_hex(0x{value[1:]})"


def style(obj, key, value):
    return f"lv_obj_set_style_{key}({obj}, {value}, LV_PART_MAIN);"


def compile_widget(widget, token, screen, width, ids, profiles):
    kind = widget["type"]
    x, y = widget["x"], widget["y"]
    w, h = widget.get("width", width - x), widget.get("height", 0)
    scale = widget["scale"]
    text = json.dumps(widget.get("text", ""))
    colour = hex_color(widget["color"])
    suffix = f"_{token}"
    obj = "obj" + suffix
    series = "series" + suffix
    parent = f"screens[{screen}]"
    source = widget.get("source")
    reading = f"readings[{ids.index(source)}]" if source is not None else ""
    build, update, events = [], [], []
    create = {
        "text": "label",
        "metric": "label",
        "bitmap": "image",
        "line": "line",
        "rect": "obj",
        "bar": "bar",
        "chart": "chart",
        "indicator": "obj",
        "button": "button",
    }[kind]
    build.append(f"{obj} = lv_{create}_create({parent});")
    build.append(f"lv_obj_set_pos({obj}, {x}, {y});")
    if kind in ("text", "metric"):
        font = {1: "montserrat_14", 2: "montserrat_20", 3: "montserrat_28"}[scale]
        if scale == 1 and widget.get("font") == "compact":
            font = "montserrat_10"
        build.extend(
            [
                f"lv_obj_set_width({obj}, {w});",
                f"lv_label_set_long_mode({obj}, LV_LABEL_LONG_CLIP);",
                style(obj, "text_color", colour),
                style(obj, "text_font", f"&lv_font_{font}"),
                f"lv_label_set_text({obj}, {text});",
            ]
        )
        if kind == "metric":
            update.append(
                f"if (isfinite({reading})) {{ char value{suffix}[64]; "
                f'snprintf(value{suffix}, sizeof(value{suffix}), "%s%.*f", {text}, '
                f"{widget.get('decimals', 2)}, {reading}); lv_label_set_text({obj}, value{suffix}); }}"
            )
            update.append(
                f"else lv_label_set_text({obj}, {json.dumps(widget.get('text', '') + '?')});"
            )
    elif kind == "bitmap":
        from .display import color

        data = bytes.fromhex(widget["data"])
        if widget.get("format") == "rgb565":
            pixels = [
                int.from_bytes(data[i : i + 2], "big") for i in range(0, len(data), 2)
            ]
        else:
            foreground = color(widget["color"])
            background = color(widget["_background"])
            pixels = [
                foreground if data[i // 8] & (128 >> (i % 8)) else background
                for i in range(w * h)
            ]
        array = ", ".join(f"0x{pixel:04x}" for pixel in pixels)
        build.extend(
            [
                f"alignas(4) static const uint16_t pixels{suffix}[] = {{{array}}};",
                f"static lv_image_dsc_t image{suffix} = {{}};",
                f"image{suffix}.header.magic = LV_IMAGE_HEADER_MAGIC;",
                f"image{suffix}.header.cf = LV_COLOR_FORMAT_RGB565;",
                f"image{suffix}.header.w = {w}; image{suffix}.header.h = {h}; image{suffix}.header.stride = {w * 2};",
                f"image{suffix}.data_size = sizeof(pixels{suffix});",
                f"image{suffix}.data = reinterpret_cast<const uint8_t *>(pixels{suffix});",
                f"lv_image_set_src({obj}, &image{suffix});",
                f"lv_image_set_pivot({obj}, 0, 0); lv_image_set_scale({obj}, {scale * 256});",
            ]
        )
    elif kind == "line":
        build.extend(
            [
                f"static const lv_point_precise_t points{suffix}[] = {{{{0, 0}}, {{{w-1}, {h-1}}}}};",
                f"lv_line_set_points({obj}, points{suffix}, 2);",
                style(obj, "line_color", colour),
                style(obj, "line_width", "1"),
            ]
        )
    else:
        build.append(f"lv_obj_set_size({obj}, {w}, {h});")
        build.append(style(obj, "pad_all", "0"))
        if kind in ("rect", "indicator"):
            filled = kind == "indicator" or widget.get("filled", False)
            build.extend(
                [
                    style(obj, "radius", "0"),
                    style(obj, "border_width", "1"),
                    style(obj, "border_color", colour),
                    style(obj, "bg_color", colour),
                    style(obj, "bg_opa", "LV_OPA_COVER" if filled else "LV_OPA_TRANSP"),
                ]
            )
        if kind in ("bar", "chart"):
            low, high = map(float, profiles[source]["metric"]["range"])
            value = f"int(fminf(100, fmaxf(0, 100 * ({reading} - {low!r}f) / {high-low!r}f)))"
            if kind == "bar":
                build.append(
                    f"lv_obj_set_style_bg_color({obj}, {colour}, LV_PART_INDICATOR);"
                )
                update.extend(
                    [
                        f"if (isfinite({reading})) {{ lv_obj_remove_flag({obj}, LV_OBJ_FLAG_HIDDEN); "
                        f"lv_bar_set_value({obj}, {value}, LV_ANIM_OFF); }}",
                        f"else lv_obj_add_flag({obj}, LV_OBJ_FLAG_HIDDEN);",
                    ]
                )
            else:
                build.extend(
                    [
                        f"lv_chart_set_point_count({obj}, 16);",
                        f"{series} = lv_chart_add_series({obj}, {colour}, LV_CHART_AXIS_PRIMARY_Y);",
                    ]
                )
                update.append(
                    f"lv_chart_set_next_value({obj}, {series}, isfinite({reading}) ? {value} : LV_CHART_POINT_NONE);"
                )
        if kind == "indicator":
            update.append(
                style(
                    obj,
                    "bg_opa",
                    f"!isfinite({reading}) ? LV_OPA_TRANSP : {reading} > 0 ? LV_OPA_COVER : LV_OPA_30",
                )
            )
        if kind == "button":
            label = "label" + suffix
            build.extend(
                [
                    style(obj, "bg_color", colour),
                    f"lv_obj_t *{label} = lv_label_create({obj});",
                    f"lv_label_set_text({label}, {text}); lv_obj_center({label});",
                    f"lv_obj_add_event_cb({obj}, [](lv_event_t *) {{ localScreen = {widget['target']}; }}, LV_EVENT_CLICKED, nullptr);",
                ]
            )
            events.extend(
                [
                    f"const bool pressed{suffix} = isfinite({reading}) && {reading} >= 1;",
                    f"if (screen == {screen} && pressed{suffix} && !held{suffix}) "
                    f"lv_obj_send_event({obj}, LV_EVENT_CLICKED, nullptr);",
                    f"held{suffix} = pressed{suffix};",
                ]
            )
    build.append(f"lv_obj_remove_flag({obj}, LV_OBJ_FLAG_SCROLLABLE);")
    declarations = [f"lv_obj_t *{obj};"]
    if kind == "chart":
        declarations.append(f"lv_chart_series_t *{series};")
    if kind == "button":
        declarations.append(f"bool held{suffix};")
    return declarations, build, update, events


def compile_panel(module, driver, design, panel, ids, profiles):
    width, height = resolution(design, *panel)
    namespace = f"lvgl_{driver}"
    declarations, build, update, events = [], [], [], []
    for index, screen in enumerate(design["screens"]):
        build.extend(
            [
                f"screens[{index}] = lv_obj_create(nullptr);",
                style(f"screens[{index}]", "bg_color", hex_color(screen["background"])),
                f"lv_obj_remove_flag(screens[{index}], LV_OBJ_FLAG_SCROLLABLE);",
            ]
        )
        for number, widget in enumerate(screen["widgets"]):
            declared, created, sampled, bound_events = compile_widget(
                {**widget, "_background": screen["background"]},
                f"{index}_{number}",
                index,
                width,
                ids,
                profiles,
            )
            declarations.extend(declared)
            build.extend(created)
            update.extend(sampled)
            events.extend(bound_events)
    if design.get("theme") == "flat":
        theme = "lv_display_set_theme(panel, nullptr);"
    else:
        theme = ""
    flush_oled = (
        f"if (lv_display_flush_is_last(panel)) {driver}::flush();"
        if module.startswith("ssd1306")
        else ""
    )
    return f"""
namespace {namespace} {{
lv_display_t *panel;
lv_obj_t *screens[{len(design['screens'])}];
int localScreen = {design.get('active', 0)};
alignas(4) uint16_t drawBuffer[{width} * 12];
{chr(10).join(declarations)}

void flush(lv_display_t *panel, const lv_area_t *area, uint8_t *pixels) {{
    if (!{driver}::available || {driver}::waking || {driver}::sleeping ||
        {driver}::blanked || {driver}::brightness == 0) {{
        lv_display_flush_ready(panel);
        return;
    }}
    const int width = area->x2 - area->x1 + 1;
    const auto *data = reinterpret_cast<const uint16_t *>(pixels);
    const int stride = lv_draw_buf_width_to_stride(width, LV_COLOR_FORMAT_RGB565) / sizeof(uint16_t);
    if (stride == width) {{
        {driver}::drawImage(data, area->x1, area->y1, width, area->y2 - area->y1 + 1, 1);
    }} else {{
        for (int row = area->y1; row <= area->y2; ++row, data += stride)
            {driver}::drawImage(data, area->x1, row, width, 1, 1);
    }}
    {flush_oled}
    lv_display_flush_ready(panel);
}}

void create() {{
    panel = lv_display_create({width}, {height});
    if (!panel) return;
    lv_display_set_default(panel);
    lv_display_set_color_format(panel, LV_COLOR_FORMAT_RGB565);
    lv_display_set_buffers(panel, drawBuffer, nullptr, sizeof(drawBuffer), LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(panel, flush);
    {theme}
    {chr(10).join(build)}
}}
}}

void update_{driver}() {{
    using namespace {namespace};
    static bool suspended = true;
    if (!{driver}::available || {driver}::waking || {driver}::sleeping ||
        {driver}::blanked || {driver}::brightness == 0) {{
        if (panel && !suspended) lv_display_enable_invalidation(panel, false);
        suspended = true;
        return;
    }}
    static uint32_t sampledAt;
    const uint32_t now = millis();
    if (!panel) create();
    if (!panel) return;
    const int screen = {driver}::screenSelection < 0 ? localScreen : {driver}::screenSelection;
    if (suspended) {{
        suspended = false;
        {driver}::fillScreen(0);
        lv_display_enable_invalidation(panel, true);
        lv_obj_invalidate(lv_display_get_screen_active(panel));
    }}
    if (screens[screen] != lv_display_get_screen_active(panel)) lv_screen_load(screens[screen]);
    {chr(10).join(events)}
    if (uint32_t(now - sampledAt) >= 250) {{
        sampledAt = now;
        {chr(10).join(update)}
    }}
}}
"""
