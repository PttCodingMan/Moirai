import unittest

from listutil import chunk, dedupe, flatten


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
    def test_flattens_one_level_only(self):
        self.assertEqual(flatten([1, [2, 3], [[4]], []]), [1, 2, 3, [4]])

    def test_user_walkthrough_chunk_then_flatten_round_trips(self):
        data = [1, 2, 3, 4, 5]
        self.assertEqual(flatten(chunk(dedupe(data + data), 2)), data)

    def test_does_not_modify_input(self):
        data = [[1], [2]]
        flatten(data)
        self.assertEqual(data, [[1], [2]])


if __name__ == "__main__":
    unittest.main()
