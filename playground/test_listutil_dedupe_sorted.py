import unittest

from listutil import chunk, dedupe, flatten


class DedupeSortedTest(unittest.TestCase):
    def test_returns_unique_items_in_sorted_order(self):
        self.assertEqual(dedupe([3, 1, 3, 2, 1]), [1, 2, 3])

    def test_empty_input_gives_empty_list(self):
        self.assertEqual(dedupe([]), [])

    def test_does_not_modify_input(self):
        data = [2, 1, 2]
        dedupe(data)
        self.assertEqual(data, [2, 1, 2])

    def test_user_walkthrough_dedupe_then_chunk_then_flatten(self):
        data = [5, 3, 5, 1, 3, 4, 2]
        self.assertEqual(flatten(chunk(dedupe(data), 2)), [1, 2, 3, 4, 5])


if __name__ == "__main__":
    unittest.main()
