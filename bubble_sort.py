"""Stable in-place bubble sort. Run demo_bubble_sort.py for the walkthrough."""

import argparse
from dataclasses import dataclass


def bubble_sort(arr, *, descending=False, key=None, trace=False, practice=False):
    """Sort arr in place, print the totals and return Stats. key selects a field."""
    n = len(arr)
    comparisons = 0
    swaps = 0

    if practice:
        print("开始", arr)

    # 每轮结束，右端多一个排好位置的元素。
    for i in range(n - 1):
        swapped = False
        swaps_before = swaps
        if practice:
            print("第", i + 1, "轮")

        for j in range(n - i - 1):
            left = arr[j]
            right = arr[j + 1]
            if key is not None:  # Compare one field, move the whole item.
                left = key(left)
                right = key(right)

            comparisons += 1
            if descending:
                need_swap = left < right
            else:
                need_swap = left > right

            # 只交换顺序不对的邻居。相等时不交换，保持原顺序。
            if need_swap:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
                swaps += 1
                swapped = True

            if practice:
                print("比较", left, "和", right, "→", arr)

        if trace:
            print(f"Pass {i + 1}  {arr}  comparisons={n - i - 1}  swaps={swaps - swaps_before}")
        if not swapped:
            if trace:
                print("No swaps in this pass. Stop early.  本轮没有交换，提前结束。")
            break

    if practice:
        print("结果", arr)
        print("比较次数", comparisons, "交换次数", swaps)
    else:
        print(f"Total  comparisons={comparisons} swaps={swaps}")
    return Stats(comparisons, swaps)


@dataclass(frozen=True)
class Stats:
    comparisons: int
    swaps: int


def duration_of(test_case):
    """排测试用例时，只比较耗时。交换时仍然移动整个用例。"""
    return test_case["duration"]


# 下面是终端演示入口。讲算法时，只需解释上面的 bubble_sort 函数。
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("numbers", nargs="*", type=int, help="用空格分隔整数")
    parser.add_argument("--desc", action="store_true", help="从大到小")
    parser.add_argument("--trace", action="store_true", help="打印每一轮的结果")
    parser.add_argument("--practice", action="store_true", help="逐对比较并打印当前列表")
    parser.add_argument("--objects", action="store_true", help="演示按测试耗时排序")
    args = parser.parse_args()

    items = args.numbers
    if args.objects:
        items = [
            {"case": "A", "duration": 3},
            {"case": "B", "duration": 1},
            {"case": "C", "duration": 3},
        ]
        bubble_sort(items, descending=args.desc, key=duration_of, trace=args.trace, practice=args.practice)
    else:
        bubble_sort(items, descending=args.desc, trace=args.trace, practice=args.practice)
    if not args.practice:
        print(items)
