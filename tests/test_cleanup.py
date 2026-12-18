import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleanup import clean_text


class TestCleanText(unittest.TestCase):
    def test_filler_removed(self):
        self.assertEqual(clean_text("um hello uh world"), "Hello world.")

    def test_capitalize_and_period(self):
        self.assertEqual(clean_text("hello there this is bob"), "Hello there this is bob.")

    def test_spoken_comma_and_period(self):
        self.assertEqual(clean_text("send the report comma then go home period"),
                         "Send the report, then go home.")

    def test_new_line_command(self):
        self.assertEqual(clean_text("first line new line second line"),
                         "First line\nsecond line.")

    def test_new_paragraph_command(self):
        self.assertEqual(clean_text("para one new paragraph para two"),
                         "Para one\n\npara two.")

    def test_question_mark(self):
        self.assertEqual(clean_text("where are you question mark"),
                         "Where are you?")

    def test_empty_and_whitespace(self):
        self.assertEqual(clean_text("   "), "")
        self.assertEqual(clean_text(""), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
