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

    def test_keeps_chinese_characters(self):
        self.assertEqual(slugify("你好 World"), "你好-world")

    def test_chinese_punctuation_separates_words(self):
        self.assertEqual(slugify("  你好，世界！ Hello  "), "你好-世界-hello")

    def test_chinese_only_text(self):
        self.assertEqual(slugify("中文標題"), "中文標題")


class WordCountTest(unittest.TestCase):
    def test_counts_words_separated_by_any_whitespace(self):
        self.assertEqual(word_count("one two\tthree\nfour"), 4)

    def test_blank_text_has_no_words(self):
        self.assertEqual(word_count("   "), 0)

    def test_punctuation_only_fragments_are_not_words(self):
        self.assertEqual(word_count("hello , world !"), 2)

    def test_punctuation_attached_to_a_word_still_counts_one_word(self):
        self.assertEqual(word_count("Hello, world!"), 2)
        self.assertEqual(word_count("don't stop"), 2)

    def test_text_of_only_punctuation_has_no_words(self):
        self.assertEqual(word_count("... -- !? ，。"), 0)

    def test_chinese_words_and_punctuation(self):
        self.assertEqual(word_count("你好 ， 世界 ！"), 2)

    def test_digits_and_words_with_underscores_count(self):
        self.assertEqual(word_count("42 _ - a_b"), 2)

    def test_user_counts_words_in_a_sentence_with_stray_marks(self):
        text = "Wait ... what ?\n  Really !  -  yes"
        self.assertEqual(word_count(text), 4)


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
