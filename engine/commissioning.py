"""Diagnostics based on serial observations and completed build stages."""


def deployment_diagnostic(job):
    if not job or job["state"] != "failed":
        return None
    stage = job["stage"]
    log = "\n".join(job["log"]).lower()
    if any(
        text in log
        for text in (
            "access is denied",
            "permission denied",
            "resource busy",
            "port is already open",
        )
    ):
        return {
            "code": "port-busy-or-denied",
            "action": "Close other serial terminals and check the OS serial permissions.",
        }
    if "wrong --chip" in log or "not an esp32" in log:
        return {
            "code": "board-mismatch",
            "action": "Compare the chip and board markings with the selected Board Manager profile.",
        }
    if stage == "flash" and any(
        text in log
        for text in ("failed to connect", "no serial data", "wrong boot mode")
    ):
        return {
            "code": "bootloader-no-response",
            "action": "Check the USB data cable and follow the board's BOOT/EN instructions.",
        }
    messages = {
        "flash": (
            "flash-failure",
            "Review the flash log and verify that the USB connection is stable.",
        ),
        "reset": (
            "runtime-handshake",
            "Finish the reset sequence and check the re-enumerated serial port.",
        ),
        "detect": (
            "runtime-handshake",
            "Reconnect the board and compare its running firmware before applying changes.",
        ),
        "configure": (
            "configuration-unacknowledged",
            "Reconnect and read the reported revision before retrying.",
        ),
        "compile": (
            "build-failure",
            "Review the first toolchain error in Deploy Center.",
        ),
    }
    code, action = messages.get(
        stage, ("deployment-failure", "Review the recorded step and deployment log.")
    )
    return {"code": code, "action": action}


def status(
    project, checks, attached, port_path, device, readings, now, available, job, bench
):
    matching = bool(
        attached
        and attached == port_path
        and device
        and device.get("topology") == checks["revisions"].get("topology")
    )
    source_matches = not device or device.get("source_mode", "no-code") == "no-code"
    runtime_matches = (
        matching
        and source_matches
        and device.get("revision") == checks["revisions"].get("scenario")
    )
    if not available:
        connection = "no-usb-serial"
    elif port_path not in available:
        connection = "port-unavailable"
    elif attached != port_path:
        connection = "monitor-disconnected"
    elif not device or not device.get("topology"):
        connection = "awaiting-handshake"
    elif not matching:
        connection = "topology-mismatch"
    elif not source_matches:
        connection = "source-mismatch"
    elif not runtime_matches:
        connection = "revision-mismatch"
    else:
        connection = "reported-match"
    samples = {}
    if matching:
        for module in project["modules"]:
            sample = readings.get(module)
            if sample:
                age = max(0, now - sample["at"])
                samples[module] = {
                    **sample,
                    "age": age,
                    "state": "stale" if age > 3500 else sample["state"],
                }
    test = (
        {**bench, "state": "no acknowledgment"}
        if bench and bench["state"] == "sent" and now - bench["at"] > 2500
        else bench
    )
    return {
        "connection": connection,
        "samples": samples,
        "bench": test if runtime_matches else None,
        "canReset": bool(
            runtime_matches
            and checks["deployable"]
            and device.get("id")
            and not (job and job["state"] == "running")
        ),
        "canTestLed": bool(
            runtime_matches
            and checks["deployable"]
            and "led" in project["modules"]
            and not (job and job["state"] == "running")
        ),
        "deploymentDiagnostic": deployment_diagnostic(job),
    }
