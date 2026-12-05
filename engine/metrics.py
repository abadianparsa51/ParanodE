"""Named sensor channels lowered through the existing runtime driver table."""


def resources(installed, profiles, designs=None):
    designs = designs if isinstance(designs, dict) else {}
    ids = sorted(installed)
    expanded = dict(profiles)
    for module_id in sorted(installed):
        module = profiles[module_id]
        for key, metric in sorted(module.get("metrics", {}).items()):
            identifier = f"{module_id}.{key}"
            ids.append(identifier)
            expanded[identifier] = {
                "id": identifier,
                "metric": metric,
                "action": None,
                "name": f'{module["name"]} · {metric["label"]}',
            }
        for key, action in sorted(module.get("actions", {}).items()):
            design = designs.get(module_id)
            if action.get("requiresDesign") and not design:
                continue
            identifier = f"{module_id}.{key}"
            capability = dict(action)
            if action.get("requiresDesign"):
                screens = design.get("screens", []) if isinstance(design, dict) else []
                capability["range"] = [
                    0,
                    max(0, len(screens) - 1) if isinstance(screens, list) else 0,
                ]
            ids.append(identifier)
            expanded[identifier] = {
                "id": identifier,
                "metric": None,
                "action": capability,
                "name": f'{module["name"]} · {action["label"]}',
            }
    return ids, expanded
