import unittest

from mathutil import median


class MedianLowerTest(unittest.TestCase):
    def test_even_length_takes_the_lower_middle_value(self):
        self.assertEqual(median([4, 1, 3, 2]), 2)

    def test_even_length_two_values(self):
        self.assertEqual(median([10, 5]), 5)

    def test_even_length_with_duplicates_and_negatives(self):
        self.assertEqual(median([-1, -5, 7, 7]), -1)

    def test_even_length_result_is_an_element_of_the_input(self):
        self.assertIn(median([1.5, 4.5, 2.5, 9.5]), [1.5, 4.5, 2.5, 9.5])

    def test_odd_length_still_takes_the_middle_value(self):
        self.assertEqual(median([9, 1, 5]), 5)

    def test_does_not_modify_the_input(self):
        numbers = [4, 1, 3, 2]
        median(numbers)
        self.assertEqual(numbers, [4, 1, 3, 2])

    def test_empty_list_is_an_error(self):
        with self.assertRaises(ValueError):
            median([])


if __name__ == "__main__":
    unittest.main()
