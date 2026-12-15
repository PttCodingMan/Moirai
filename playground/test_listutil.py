import unittest

from listutil import chunk, dedupe, flatten, pairwise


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


class PairwiseTest(unittest.TestCase):
    def test_returns_adjacent_pairs(self):
        self.assertEqual(pairwise([1, 2, 3]), [(1, 2), (2, 3)])

    def test_fewer_than_two_items_gives_empty_list(self):
        self.assertEqual(pairwise([]), [])
        self.assertEqual(pairwise([1]), [])

    def test_user_walkthrough_dedupe_then_pairwise(self):
        self.assertEqual(pairwise(dedupe([1, 1, 2, 3, 2])), [(1, 2), (2, 3)])

    def test_accepts_any_iterable(self):
        self.assertEqual(pairwise("abc"), [("a", "b"), ("b", "c")])


if __name__ == "__main__":
    unittest.main()
