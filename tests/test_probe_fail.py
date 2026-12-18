import unittest


class Probe(unittest.TestCase):
    def test_fails_on_purpose(self):
        self.fail("probe: tests-passed must turn red")
