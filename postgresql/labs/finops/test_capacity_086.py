import io
import unittest
from pathlib import Path
from capacity_086 import forecast, exposure, costs


class CapacityTests(unittest.TestCase):
    def test_base(self):
        series, first = forecast(2, 4, ".2", ".08")
        self.assertEqual(first, 7)
        self.assertEqual(f"{series[7]:.3f}", "3.428")

    def test_linear_equal(self):
        self.assertEqual(forecast(2, 4, ".2", ".2", "linear")[1], 6)

    def test_already_at_limit(self):
        self.assertEqual(forecast(4, 4, 0, 0)[1], 0)

    def test_flat(self):
        self.assertIsNone(forecast(1, 4, 0, 0)[1])

    def test_invalid(self):
        for value in (1, -1, "NaN", "Infinity"):
            self.assertRaises(ValueError, forecast, 1, 4, value, ".08")

    def test_wal(self):
        self.assertEqual(exposure(10, 110, 60, 4), 24000)

    def test_reset(self):
        self.assertRaises(ValueError, exposure, 101, 100, 5, 1)

    def test_interval(self):
        self.assertRaises(ValueError, exposure, 0, 100, 0, 1)

    def calculate(self, option):
        header = Path(__file__).with_name("086-capacity-cost-model.csv").read_text().splitlines()[0]
        data = header + "\nbaseline,600,200,50,75,25,50,0,,,,,,\n" + option
        return list(costs(io.StringIO(data)))[1]

    def test_payback(self):
        self.assertEqual(self.calculate("option,500,200,50,75,25,50,300,,,,,,")[1:],
                         (900, 100, 900, 3))

    def test_loss(self):
        self.assertEqual(self.calculate("option,700,200,50,75,25,50,300,,,,,,")[2:],
                         (-100, -1500, None))

    def test_blank(self):
        self.assertRaises(ValueError, self.calculate, "option,,200,50,75,25,50,300,,,,,,")

    def test_duplicate_header(self):
        header = Path(__file__).with_name("086-capacity-cost-model.csv").read_text().splitlines()[0]
        source = header + ",compute_monthly_usd\nbaseline,600,400,0,0,0,0,0,,,,,,,0\n"
        with self.assertRaisesRegex(ValueError, "duplicate cost column"):
            list(costs(io.StringIO(source)))

    def test_missing_header(self):
        with self.assertRaises(ValueError):
            list(costs(io.StringIO("scenario,compute_monthly_usd\nbaseline,600\n")))

    def test_short_record(self):
        self.assertRaises(ValueError, self.calculate, "option,500,200,50,75,25,50,300")

    def test_duplicate(self):
        self.assertRaises(ValueError, self.calculate, "baseline,500,200,50,75,25,50,300,,,,,,")


if __name__ == "__main__":
    unittest.main()
