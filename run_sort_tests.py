"""Run just the bubble sort tests from PyCharm or a terminal."""
from pathlib import Path
import unittest


if __name__ == "__main__":
    tests = Path(__file__).resolve().parent / "tests"
    suite = unittest.defaultTestLoader.discover(str(tests), pattern="test_sort.py")
    if suite.countTestCases() == 0:
        raise SystemExit("No sorting tests found. Check tests/test_sort.py.")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
