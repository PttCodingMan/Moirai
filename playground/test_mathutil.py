import unittest

from mathutil import mean, median, mode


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
