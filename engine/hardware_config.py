"""Validate module settings and lower them to safe firmware constants."""

import re


def check_descriptors(module, require, path):
    descriptors = module.get("settings", {})
    require(isinstance(descriptors, dict), path, "Module settings must be an object.")
    constants = {signal["name"] for signal in module["signals"]} | {
        "CHANNEL",
        "SDA_PIN",
        "SCL_PIN",
        "UART_NUMBER",
    }
    for name, item in descriptors.items():
        require(
            re.fullmatch(r"[a-z][A-Za-z0-9]{0,31}", name) and isinstance(item, dict),
            path,
            "Invalid setting descriptor.",
        )
        constant = item.get("constant")
        require(
            isinstance(constant, str)
            and re.fullmatch(r"[A-Z][A-Z0-9_]*", constant)
            and constant not in constants,
            path,
            "Invalid or duplicate firmware setting constant.",
        )
        constants.add(constant)
        require(
            isinstance(item.get("label"), str)
            and item["label"]
            and supported_value(item, item.get("default")),
            path,
            "Invalid setting label, bounds or default.",
        )
        choices = item.get("choices")
        if choices is not None:
            require(
                isinstance(choices, list)
                and choices
                and all(supported_value(item, value) for value in choices),
                path,
                "Invalid setting choices.",
            )
    for keys in module.get("increasingSettings", []):
        require(
            isinstance(keys, list)
            and len(keys) == 2
            and all(key in descriptors for key in keys)
            and descriptors[keys[0]]["default"] < descriptors[keys[1]]["default"],
            path,
            "Invalid increasing settings pair.",
        )


def supported_value(descriptor, value):
    low, high, choices = (
        descriptor.get("min"),
        descriptor.get("max"),
        descriptor.get("choices"),
    )
    return (
        type(value) is int
        and type(low) is int
        and type(high) is int
        and -1000000000 <= low <= value <= high <= 1000000000
        and (choices is None or isinstance(choices, list) and value in choices)
    )


def resolve_settings(project, modules, profiles):
    raw = project.get("hardwareSettings", {})
    if not isinstance(raw, dict):
        return {}, ["Hardware settings must be an object."]
    overrides, errors = {}, []
    for module_id, configured in raw.items():
        if module_id not in modules or not isinstance(configured, dict):
            errors.append("Hardware settings must belong to an installed module.")
            continue
        module = profiles[module_id]
        descriptors = module.get("settings", {})
        resolved = {key: item["default"] for key, item in descriptors.items()}
        for key, value in configured.items():
            if key not in descriptors or not supported_value(descriptors[key], value):
                errors.append(f"{module['name']} has an unsupported value for {key}.")
            else:
                resolved[key] = value
        for low, high in module.get("increasingSettings", []):
            if resolved[low] >= resolved[high]:
                errors.append(
                    f"{module['name']}: {descriptors[low]['label']} must be below {descriptors[high]['label']}."
                )
        if module_id == "voltage-divider":
            tolerance = resolved["tolerancePermille"] / 1000
            upper = resolved["upperOhms"] * (1 - tolerance)
            lower = resolved["lowerOhms"] * (1 + tolerance)
            if resolved["maximumMv"] * lower / (upper + lower) > 3000:
                errors.append(
                    "Voltage divider worst-case ADC input exceeds 3.0 V; reduce the source maximum or change the divider."
                )
        changed = {
            key: value
            for key, value in resolved.items()
            if value != descriptors[key]["default"]
        }
        if changed:
            overrides[module_id] = changed
    return overrides, errors
