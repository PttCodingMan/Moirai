import unittest

from mathutil import clamp, cube, mean, median, mode, sign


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
    def test_returns_the_most_common_number(self):
        self.assertEqual(mode([1, 2, 2, 3]), 2)

    def test_tie_takes_the_smallest(self):
        self.assertEqual(mode([3, 1, 3, 1]), 1)

    def test_empty_list_is_an_error(self):
        with self.assertRaises(ValueError):
            mode([])


class ClampTest(unittest.TestCase):
    def test_keeps_a_value_inside_the_range(self):
        self.assertEqual(clamp(5, 1, 10), 5)

    def test_cuts_values_outside_the_range(self):
        self.assertEqual((clamp(-3, 1, 10), clamp(30, 1, 10)), (1, 10))


class SignTest(unittest.TestCase):
    def test_gives_the_sign_of_a_number(self):
        self.assertEqual([sign(-4), sign(0), sign(2.5)], [-1, 0, 1])


class CubeTest(unittest.TestCase):
    def test_raises_to_the_third_power(self):
        self.assertEqual([cube(-2), cube(0), cube(3)], [-8, 0, 27])


if __name__ == "__main__":
    unittest.main()
