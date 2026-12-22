from contextlib import redirect_stdout
from io import StringIO
import unittest
from bubble_sort import bubble_sort, Stats


class BubbleSortTests(unittest.TestCase):
    def test_screenshot_and_full_sort_agree(self):
        from lesson.bubble_sort_start import bubble_sort as start
        for arr in ([], [8], [2, -3, 2, 1], [1, 2, 3], [4, 2, 3, 1]):
            example = arr.copy()
            start(example)
            self.check(arr, example)

    def test_practice_walkthrough(self):
        with redirect_stdout(StringIO()) as output:
            values = [4, 2, 3, 1]
            stats = bubble_sort(values, practice=True)
        self.assertEqual(stats, Stats(6, 5))
        self.assertEqual(values, [1, 2, 3, 4])
        lines = output.getvalue().splitlines()
        self.assertEqual(lines.count("比较 2 和 3 → [2, 3, 1, 4]"), 1)
        self.assertEqual(lines[-1], "比较次数 6 交换次数 5")

    def check(self, data, expected, stats=None, **options):
        with redirect_stdout(StringIO()) as output:
            result = bubble_sort(data, **options)
        self.assertEqual(data, expected)
        self.assertIn(f"comparisons={result.comparisons} swaps={result.swaps}", output.getvalue())
        if stats is not None:
            self.assertEqual(result, Stats(*stats))

    def test_empty(self):
        self.check([], [], (0, 0))

    def test_one(self):
        self.check([8], [8], (0, 0))

    def test_duplicates(self):
        self.check([2, 1, 2, 1], [1, 1, 2, 2], (6, 3))

    def test_negative(self):
        self.check([-2, 0, -7, 3], [-7, -2, 0, 3], (6, 2))

    def test_sorted_early_stop(self):
        self.check([0, 1, 2, 3], [0, 1, 2, 3], (3, 0))

    def test_reverse(self):
        self.check([4, 3, 2, 1], [1, 2, 3, 4], (6, 6))

    def test_descending(self):
        self.check([0, 3, -2, 3], [3, 3, 0, -2], (6, 3), descending=True)
        self.check([4, 3, 2, 1], [4, 3, 2, 1], (3, 0), descending=True)

    def test_equal_keys_early_stop(self):
        self.check([4, 4, 4], [4, 4, 4], (2, 0), descending=True)

    def test_stable_in_both_directions(self):
        a, b, c, d = [dict(name=name, ms=ms) for name, ms in zip("ABCD", [2, 1, 2, 1])]
        for desc, order in [(False, [b, d, a, c]), (True, [a, c, b, d])]:
            data = [a, b, c, d]
            self.check(data, order, key=lambda x: x["ms"], descending=desc)
            for actual, expected in zip(data, order):
                self.assertIs(actual, expected)

    def test_each_pass_matches_the_hand_trace(self):
        with redirect_stdout(StringIO()) as output:
            stats = bubble_sort([4, 2, 3, 1], trace=True)
        self.assertEqual(stats, Stats(6, 5))
        self.assertEqual(output.getvalue().splitlines(), [
            "Pass 1  [2, 3, 1, 4]  comparisons=3  swaps=3",
            "Pass 2  [2, 1, 3, 4]  comparisons=2  swaps=1",
            "Pass 3  [1, 2, 3, 4]  comparisons=1  swaps=1",
            "Total  comparisons=6 swaps=5",
        ])

    def test_early_stop_after_an_initial_swap(self):
        self.check([2, 1, 3, 4, 5], [1, 2, 3, 4, 5], (7, 1))
