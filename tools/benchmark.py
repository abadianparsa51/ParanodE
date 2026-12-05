"""Measure core operations on the bundled Proximity LED project."""

import platform
from statistics import median
from timeit import repeat

from engine.project import firmware, new_project, simulate_project, validate


def main():
    project = new_project("proximity-led")
    inputs = [
        {"at": 0, "sensor": "hc-sr04", "value": 80},
        {"at": 600, "sensor": "hc-sr04", "value": 20},
        {"at": 1200, "sensor": "hc-sr04", "value": None},
    ]
    operations = [
        ("Project validation", lambda: validate(project)),
        ("Firmware composition", lambda: firmware(project)),
        ("Virtual 2.8 s scenario", lambda: simulate_project(project, 2800, inputs)),
    ]
    print(f"{platform.system()} / Python {platform.python_version()}")
    for name, run in operations:
        run()
        times = repeat(run, number=500, repeat=5)
        print(
            f"{name}: {median(times) * 2:.3f} ms per operation (median of five batches of 500)"
        )


if __name__ == "__main__":
    main()
