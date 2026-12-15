import unittest

from textutil import slugify, truncate, word_count


class SlugifyTest(unittest.TestCase):
    def test_lowercases_and_joins_words_with_hyphens(self):
        self.assertEqual(slugify("Hello World"), "hello-world")

    def test_drops_punctuation_and_extra_spaces(self):
        self.assertEqual(slugify("  Hello,   World!  "), "hello-world")

    def test_empty_text_gives_empty_slug(self):
        self.assertEqual(slugify(""), "")

    def test_keeps_underscores(self):
        self.assertEqual(slugify("a_b"), "a_b")

    def test_underscores_stay_inside_words_while_spaces_become_hyphens(self):
        self.assertEqual(slugify("My_File Name_v2!"), "my_file-name_v2")


class WordCountTest(unittest.TestCase):
    def test_counts_words_separated_by_any_whitespace(self):
        self.assertEqual(word_count("one two\tthree\nfour"), 4)

    def test_blank_text_has_no_words(self):
        self.assertEqual(word_count("   "), 0)


class TruncateTest(unittest.TestCase):
    def test_short_text_unchanged(self):
        self.assertEqual(truncate("hello", 5), "hello")

    def test_long_text_cut_with_ellipsis_within_n(self):
        result = truncate("hello world", 8)
        self.assertEqual(result, "hello w…")
        self.assertEqual(len(result), 8)

    def test_tiny_n(self):
        self.assertEqual(truncate("hello", 1), "…")
        self.assertEqual(truncate("hello", 0), "")


if __name__ == "__main__":
    unittest.main()
