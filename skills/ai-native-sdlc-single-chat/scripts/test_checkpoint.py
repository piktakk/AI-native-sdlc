import json
import unittest
from unittest.mock import patch
from checkpoint import record


class Checkpoint(unittest.TestCase):
    def test_record(self):
        with patch("builtins.open", side_effect=AssertionError):
            data = json.loads(record("ADM", "A", "tested", "proof=" + "A"*64))
        self.assertEqual(data["state"], "tested")
        self.assertEqual(data["evidence"], {"proof": "a"*64})

    def test_no_paths(self):
        for arg in ("../B", "/dev/null", "link/file", "C:/junction/file", "proof=x"):
            with self.assertRaises(ValueError):
                record("ADM", "A", "review", arg)
        for args in [("..", "A", "started"), ("ADM", "../B", "tested"),
                     ("ADM", "A", "passed"), ("T", "A", "review", *(["x="+"a"*64]*2))]:
            with self.assertRaises(ValueError):
                record(*args)
