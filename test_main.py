import unittest
from main import verify, EXPECTED


class Verdict(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(verify(EXPECTED),"通过")

    def test_extra_boxes(self):
        self.assertEqual(verify([[0,0],[1,2],[1,4]]),"发现异常")

    def test_duplicate(self):
        self.assertEqual(verify([[0,0],[1,2],[2,4]]),"发现异常")

    def test_no_evidence(self):
        for states in ([], EXPECTED[:2], [[0,0],[0,0],[1,2]]):
            self.assertEqual(verify(states),"无法判定")
