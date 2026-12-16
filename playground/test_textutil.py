import unittest

from textutil import slugify, truncate, word_count


class SlugifyTest(unittest.TestCase):
    def test_lowercases_and_joins_words_with_hyphens(self):
        self.assertEqual(slugify("Hello World"), "hello-world")

    def test_drops_punctuation_and_extra_spaces(self):
        self.assertEqual(slugify("  Hello,   World!  "), "hello-world")

    def test_empty_text_gives_empty_slug(self):
        self.assertEqual(slugify(""), "")


class WordCountTest(unittest.TestCase):
    def test_counts_words_separated_by_any_whitespace(self):
        self.assertEqual(word_count("one two\tthree\nfour"), 4)

    def test_blank_text_has_no_words(self):
        self.assertEqual(word_count("   "), 0)


class TruncateTest(unittest.TestCase):
    def test_text_within_limit_is_unchanged(self):
        self.assertEqual(truncate("hello", 5), "hello")
        self.assertEqual(truncate("hi", 5), "hi")
        self.assertEqual(truncate("", 3), "")

    def test_longer_text_is_cut_and_ends_with_ellipsis(self):
        self.assertEqual(truncate("hello world", 8), "hello w…")

    def test_result_is_exactly_n_characters_when_cut(self):
        for n in range(1, 11):
            self.assertEqual(len(truncate("hello world", n)), n)

    def test_limit_of_one_leaves_only_the_ellipsis(self):
        self.assertEqual(truncate("hello", 1), "…")

    def test_limit_of_zero_or_less_gives_empty_text(self):
        self.assertEqual(truncate("hello", 0), "")
        self.assertEqual(truncate("hello", -3), "")

    def test_counts_characters_not_bytes(self):
        self.assertEqual(truncate("你好世界", 3), "你好…")
        self.assertEqual(truncate("你好世界", 4), "你好世界")

    def test_user_shortens_titles_for_a_list_view(self):
        titles = ["Short", "A much longer article title", "Exactly ten"]
        shown = [truncate(title, 11) for title in titles]
        self.assertEqual(shown, ["Short", "A much lon…", "Exactly ten"])
        self.assertTrue(all(len(title) <= 11 for title in shown))


if __name__ == "__main__":
    unittest.main()
