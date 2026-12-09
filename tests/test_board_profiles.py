import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"

BOARD_ID = "esp32-c6-devkitc-1"


class TestESP32C6BoardProfile(unittest.TestCase):

    def setUp(self):
        boards = json.loads((ENGINE / "boards.json").read_text())

        self.board = next(b for b in boards if b["id"] == BOARD_ID)

        self.pinout = json.loads((ENGINE / "pinouts.json").read_text())[BOARD_ID]

        self.adc = json.loads((ENGINE / "adc-pins.json").read_text())[BOARD_ID]

    def test_left_header(self):
        expected = [
            "3V3",
            "RST",
            "D4",
            "D5",
            "D6",
            "D7",
            "D0",
            "D1",
            "D8",
            "D10",
            "D11",
            "D2",
            "D3",
            "5V",
            "GND",
            "NC",
        ]

        self.assertEqual(self.pinout["left"], expected)

    def test_right_header(self):
        expected = [
            "GND",
            "TX",
            "RX",
            "D15",
            "D23",
            "D22",
            "D21",
            "D20",
            "D19",
            "D18",
            "D9",
            "GND",
            "D13",
            "D12",
            "GND",
            "NC",
        ]

        self.assertEqual(self.pinout["right"], expected)

    def test_uart_aliases(self):
        self.assertEqual(self.pinout["aliases"]["TX"], 16)
        self.assertEqual(self.pinout["aliases"]["RX"], 17)

    def test_gpio_mapping(self):
        expected = set(range(24)) - {14}

        actual = {int(pin) for pin in self.board["pins"]}

        self.assertEqual(actual, expected)

    def test_header_gpio_exists(self):
        headers = self.pinout["left"] + self.pinout["right"]

        for label in headers:
            if label.startswith("D") and label[1:].isdigit():
                self.assertIn(label[1:], self.board["pins"])

    def test_strapping_pins(self):
        for gpio in [4, 5, 8, 9, 15]:
            self.assertIn("strapping", str(self.board["pins"][str(gpio)]).lower())

    def test_adc_policy(self):
        # Currently permitted by ParanodE,
        # not the full silicon ADC capability.
        self.assertEqual(set(self.adc), {0, 1, 2, 3, 6})

        for gpio in self.adc:
            self.assertIsInstance(self.board["pins"][str(gpio)], list)

    def test_automatic_assignment(self):
        for gpio in self.board["order"]:
            self.assertIsInstance(self.board["pins"][str(gpio)], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
