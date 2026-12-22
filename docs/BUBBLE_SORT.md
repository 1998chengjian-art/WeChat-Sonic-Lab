# Bubble sort walkthrough

Run the following commands from the checkout root with Python 3.9 or later. Task 2 uses only the standard library. No phones or running server are required.

```sh
python3 demo_bubble_sort.py
python3 run_sort_tests.py
python3 bubble_sort.py --practice 4 2 3 1
python3 bubble_sort.py --desc --trace 4 2 3 1
python3 bubble_sort.py --objects --trace
```

Open [the demo](../demo_bubble_sort.py) in PyCharm and edit the input list to try another example. [The implementation](../bubble_sort.py) mutates the list in place and returns statistics. [The smaller exercise](../lesson/bubble_sort_start.py) isolates the nested loops for a first reading.

```python
from bubble_sort import bubble_sort, duration_of

numbers = [4, 2, 3, 1]
stats = bubble_sort(numbers, trace=True)
assert numbers == [1, 2, 3, 4]
assert (stats.comparisons, stats.swaps) == (6, 5)

cases = [
    {"case": "A", "duration": 3},
    {"case": "B", "duration": 1},
    {"case": "C", "duration": 3},
]
bubble_sort(cases, key=duration_of, descending=True)
assert [item["case"] for item in cases] == ["A", "C", "B"]
```

## Trace by hand

The inner loop compares neighbours. On the first ascending pass, 4 swaps with 2, then 3, then 1. The largest value reaches its final position. Each following pass excludes one more settled item on the right. Each row below counts only that pass.

| Pass | List after the pass | Key comparisons | Swaps |
| --- | --- | ---: | ---: |
| 1 | [2, 3, 1, 4] | 3 | 3 |
| 2 | [2, 1, 3, 4] | 2 | 1 |
| 3 | [1, 2, 3, 4] | 1 | 1 |
| Total | [1, 2, 3, 4] | 6 | 5 |

For descending order, start from the original input. Pass one yields [4, 3, 2, 1]. Pass two finds no inversion and exits. The totals are five comparisons and one swap. Every call prints both totals, including zero for an empty list or singleton.

## Stability and cost

Only swap when the left key is strictly greater than the right key for ascending order or strictly smaller for descending order. Two equal keys cannot cross, so A stays ahead of C in both directions. A key only decides the comparison. A swap moves each whole record.

With constant-time key lookup and comparison, best time is O(n). An already sorted list needs one pass with n − 1 comparisons for n ≥ 2. Average and worst time are O(n²). A reversed distinct list uses n(n − 1)/2 comparisons and swaps. The in-place sort uses O(1) auxiliary space. These bounds exclude optional console output and caller-owned copies in the demo. Printing the whole list after every comparison in practice mode can dominate the run time.

[Unit tests](../tests/test_sort.py) exercise empty, singleton, duplicate, negative, sorted, reversed and mixed inputs. They also check early exit, both directions, stable ties for records and the reported counts. The algorithm does not call a built-in sorting function.
