"""Independent comparison against immutable approved reference, not agent claims."""

import argparse, sys
from pathlib import Path
from PySide6.QtGui import QImage


def compare(reference, actual):
    a, b = QImage(str(reference)), QImage(str(actual))
    if a.isNull() or b.isNull():
        raise ValueError("Missing or unreadable screenshot")
    if a.size() != b.size():
        raise ValueError("Viewport mismatch; capture at reference size")
    n = a.width() * a.height()
    different = 0
    for y in range(a.height()):
        for x in range(a.width()):
            c, d = a.pixelColor(x, y), b.pixelColor(x, y)
            if (
                max(
                    abs(c.red() - d.red()),
                    abs(c.green() - d.green()),
                    abs(c.blue() - d.blue()),
                )
                > 24
            ):
                different += 1
    return different / n


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("reference")
    p.add_argument("actual")
    a = p.parse_args()
    try:
        ratio = compare(a.reference, a.actual)
        print(f"Pixel mismatch: {ratio:.2%}; provisional threshold 5%")
        sys.exit(0 if ratio <= 0.05 else 1)
    except ValueError as e:
        print(e)
        sys.exit(1)
