import unittest

from listutil import chunk, dedupe, flatten, interleave


class ChunkTest(unittest.TestCase):
    def test_splits_into_groups_of_size_n_with_a_shorter_last_group(self):
        self.assertEqual(chunk([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])

    def test_size_must_be_positive(self):
        with self.assertRaises(ValueError):
            chunk([1, 2], 0)


class DedupeTest(unittest.TestCase):
    def test_keeps_the_first_occurrence_in_order(self):
        self.assertEqual(dedupe([3, 1, 3, 2, 1]), [3, 1, 2])


class FlattenTest(unittest.TestCase):
    def test_flattens_one_level(self):
        self.assertEqual(flatten([1, [2, 3], [[4]]]), [1, 2, 3, [4]])


class InterleaveTest(unittest.TestCase):
    def test_alternates_items_and_stops_at_the_shorter_list(self):
        self.assertEqual(interleave([1, 2, 3], ["a", "b"]), [1, "a", 2, "b"])


if __name__ == "__main__":
    unittest.main()
