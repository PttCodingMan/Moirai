import unittest

from mathutil import clamp, mean, median, mode


class MeanTest(unittest.TestCase):
    def test_averages_the_numbers(self):
        self.assertEqual(mean([1, 2, 3, 4]), 2.5)

    def test_empty_list_is_an_error(self):
        with self.assertRaises(ValueError):
            mean([])


class MedianTest(unittest.TestCase):
    def test_odd_length_takes_the_middle_value(self):
        self.assertEqual(median([3, 1, 2]), 2)

    def test_even_length_averages_the_two_middle_values(self):
        self.assertEqual(median([4, 1, 3, 2]), 2.5)

    def test_empty_list_is_an_error(self):
        with self.assertRaises(ValueError):
            median([])


class ModeTest(unittest.TestCase):
    def test_most_frequent_value(self):
        self.assertEqual(mode([1, 2, 2, 3, 3, 3]), 3)

    def test_tie_returns_smallest(self):
        self.assertEqual(mode([5, 1, 5, 1, 9]), 1)

    def test_single_element(self):
        self.assertEqual(mode([7]), 7)

    def test_empty_list_is_an_error(self):
        with self.assertRaises(ValueError):
            mode([])


if __name__ == "__main__":
    unittest.main()


class ClampTest(unittest.TestCase):
    def test_value_inside_range_is_unchanged(self):
        self.assertEqual(clamp(5, 0, 10), 5)

    def test_value_below_range_becomes_lo(self):
        self.assertEqual(clamp(-3, 0, 10), 0)

    def test_value_above_range_becomes_hi(self):
        self.assertEqual(clamp(42, 0, 10), 10)

    def test_bounds_are_inclusive(self):
        self.assertEqual(clamp(0, 0, 10), 0)
        self.assertEqual(clamp(10, 0, 10), 10)

    def test_lo_equal_hi_is_allowed(self):
        self.assertEqual(clamp(7, 3, 3), 3)

    def test_lo_greater_than_hi_is_an_error(self):
        with self.assertRaises(ValueError):
            clamp(5, 10, 0)

    def test_user_walkthrough_clamps_a_list_of_readings(self):
        self.assertEqual([clamp(v, 0, 100) for v in [-5, 50, 120]], [0, 50, 100])
