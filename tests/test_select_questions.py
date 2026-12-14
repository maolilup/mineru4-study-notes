import itertools
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.select_questions import select


ROOT = Path(__file__).resolve().parents[1]


class QuestionSelectionTests(unittest.TestCase):
    def test_guide_example_beats_largest_first(self):
        guide = (ROOT / "references/humanities.md").read_text(encoding="utf-8")
        data = json.loads(guide.split("```json")[1].split("```")[0])
        self.assertEqual(select(data), {"selected": ["乙", "丙"], "minimum": 2, "uncovered": []})

    def test_ties_and_disconnected_points(self):
        q = {"B": ["x"], "A": ["x"], "C": ["z", "y"], "D": ["y"]}
        self.assertEqual(select({"points": list("xyz"), "questions": q})["selected"], ["B", "C"])

    def test_invalid_or_missing(self):
        for points, q in [(["x", "x"], {}), (["x"], {"A": ["y"]}), (["x"], {"A": []})]:
            with self.assertRaises(ValueError):
                select({"points": points, "questions": q})
        result = select({"points": ["x", "y"], "questions": {"A": ["x"]}})
        self.assertEqual(result, {"selected": [], "minimum": None, "uncovered": ["y"]})

    def test_cli_rejects_duplicate_ids_and_gaps(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            for entries, expected in [('{"A":["x"],"A":["x"]}', 2), ('{}', 1), ('{"A":["x"]}', 0)]:
                path.write_text('{"points":["x"],"questions":' + entries + '}', encoding="utf-8")
                run = subprocess.run([sys.executable, ROOT / "scripts/select_questions.py", path],
                                     capture_output=True)
                self.assertEqual(run.returncode, expected, run.stderr)

    def test_small_maps_against_brute_force(self):
        rng = random.Random(71)
        for _ in range(100):
            points = list("abcdef")
            q = {str(i): rng.sample(points, rng.randint(1, 4)) for i in range(8)}
            result = select({"points": points, "questions": q})
            expected = next((list(ids) for n in range(1, len(q) + 1)
                             for ids in itertools.combinations(q, n)
                             if set().union(*(q[i] for i in ids)) == set(points)), [])
            self.assertEqual(result["selected"], expected)
