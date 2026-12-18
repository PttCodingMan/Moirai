import unittest


class Probe(unittest.TestCase):
    def test_fails_on_purpose(self):
        self.fail("probe: the leg check must turn tests-passed red")
