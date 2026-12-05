"""Read real observations from the local gpsd service over its native protocol."""

import json
import socket
import time

from .gps import BOUNDS, FIELDS


def observation(report, now):
    result = dict.fromkeys(FIELDS)
    mode = report.get("mode")
    state = "waiting"
    if type(mode) is int and mode in (2, 3):
        for field, key in {
            "latitude": "lat",
            "longitude": "lon",
            "speed": "speed",
            "heading": "track",
        }.items():
            result[field] = report.get(key)
        if mode == 3:
            result["altitude"] = report.get("altMSL")
        for field, bounds in zip(FIELDS, BOUNDS):
            value = result[field]
            if value is not None and (
                type(value) not in (float, int) or not bounds[0] <= value <= bounds[1]
            ):
                raise ValueError("gpsd reported an out-of-range measurement.")
        if result["latitude"] is None or result["longitude"] is None:
            raise ValueError("gpsd fix has no coordinates.")
        state = "valid"
    stamp = report.get("time")
    return {
        **result,
        "state": state,
        "at": now,
        "receiver_time": stamp if isinstance(stamp, str) and len(stamp) <= 40 else None,
    }


def read(device=None, port=2947, timeout=3.0):
    watch = {"enable": True, "json": True}
    if device:
        watch["device"] = device
    end = time.monotonic() + timeout
    buffer = bytearray()
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as connection:
        connection.sendall(("?WATCH=" + json.dumps(watch) + ";\n").encode())
        for _ in range(256):
            remaining = end - time.monotonic()
            if remaining <= 0:
                break
            connection.settimeout(remaining)
            try:
                chunk = connection.recv(4096)
            except TimeoutError:
                break
            if not chunk:
                break
            buffer.extend(chunk)
            while b"\n" in buffer:
                line, _, rest = buffer.partition(b"\n")
                buffer = bytearray(rest)
                if len(line) > 16384:
                    raise ValueError("gpsd report exceeded the size limit.")
                report = json.loads(line)
                if not isinstance(report, dict):
                    raise ValueError("Invalid gpsd report.")
                if report.get("class") == "ERROR":
                    raise RuntimeError("gpsd rejected the selected receiver.")
                if report.get("class") == "TPV" and (
                    not device or report.get("device") == device
                ):
                    source = report.get("device")
                    if not isinstance(source, str) or not source or len(source) > 200:
                        raise ValueError("gpsd report lacks receiver identity.")
                    return source, observation(report, time.time_ns() // 1000000)
            if len(buffer) > 16384:
                raise ValueError("gpsd report exceeded the size limit.")
    raise RuntimeError("No current position report from the local gpsd service.")
