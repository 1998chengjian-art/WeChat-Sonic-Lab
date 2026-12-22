# 用六行 Python 讲清冒泡排序

在 Mac 打开「launchers」，双击 **12 Python 冒泡排序入门.command**。先看代码，再猜每对数字是否要交换，按回车看答案。双击 **04 演示冒泡排序.command** 可以运行正式版本、单元测试和现场输入的数据。

## 在 PyCharm 演示

1. 双击「launchers → 22 用 PyCharm 演示冒泡排序」。若首次打开出现协议或信任提示，请本人查看并决定。若提示选择解释器，选择可用的 Python 3，当前 Mac 可选 `/usr/bin/python3`。排序只用标准库。
2. 打开 [demo_bubble_sort.py](../demo_bubble_sort.py)，改 `numbers` 列表，右键选择 Run。控制台会依次展示升序、降序、提前退出和同耗时对象的顺序。默认 `[4, 2, 3, 1]` 升序经过 3 轮，共比较 6 次、交换 5 次。第一轮最大的 4 到末尾，第二轮 3 归位，第三轮交换 2 和 1。
3. 切到 [bubble_sort.py](../bubble_sort.py)，在 `if need_swap:` 左侧设断点。回到演示文件点 Debug，观察 `i`、`j`、`arr`、`comparisons` 和 `swaps`。按 F8 逐行走，Mac 上必要时加 Fn。
4. 打开项目底部 Terminal，执行 `python3 -m unittest discover -s tests -p "test_sort.py" -v`。或者右键运行 [run_sort_tests.py](../run_sort_tests.py)。这 13 项只检查排序。演示对象排序时解释为什么耗时相同的 A 和 C 仍按原顺序出现。

## 先写你熟悉的升序

[入门代码](../lesson/bubble_sort_start.py) 直接修改传入的列表。运行后看 `arr`。

```python
def bubble_sort(arr):
    n = len(arr)
    for i in range(n - 1):
        for j in range(n - i - 1):
            if arr[j] > arr[j + 1]:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]

arr = [4, 2, 3, 1]
bubble_sort(arr)
print(arr)
```

| 行 | 讲法 |
| --- | --- |
| 1 | `arr` 是要排序的列表。 |
| 2 | `n` 是元素个数，这里等于 4。 |
| 3 | `i` 是已经完成的轮数，从 0 开始。排好 3 个数以后，剩下的 1 个位置也就确定了。 |
| 4 | `j` 是左边的下标。减去 `i` 是跳过末尾排好的元素，再减 1 是给右边的 `j + 1` 留位置。 |
| 5 | 比较相邻两个数，左边大才交换。 |
| 6 | 右侧先取出两个旧值，再按相反的顺序放回去。 |

第一轮先比较 4 和 2，得到 `[2, 4, 3, 1]`。再比较 4 和 3，得到 `[2, 3, 4, 1]`。最后比较 4 和 1，得到 `[2, 3, 1, 4]`。最大的 4 已经到最右边。

| 轮数 | 本轮结束 | 本轮比较 | 本轮交换 |
| --- | --- | --- | --- |
| 1 | [2, 3, 1, 4] | 3 | 3 |
| 2 | [2, 1, 3, 4] | 2 | 1 |
| 3 | [1, 2, 3, 4] | 1 | 1 |

合计比较 6 次，交换 5 次。第二轮第一次比较 2 和 3 时不需要交换。

## 正式版本怎么加功能

[正式代码](../bubble_sort.py) 沿用相同的双层循环和交换语句。每比较一对就给 `comparisons` 加 1。实际交换才给 `swaps` 加 1，并把 `swapped` 设成真。如果整轮没交换，直接结束。打开 `descending` 后，左边小才交换。传入 `key=duration_of` 就按测试耗时比较，交换时移动整条用例。两个耗时相等的用例永远不会互换，所以排序稳定。

```sh
python3 lesson/bubble_sort_start.py
python3 bubble_sort.py --practice 4 2 3 1
python3 bubble_sort.py --trace --desc 4 2 3 1
python3 bubble_sort.py --objects --trace
python3 -m unittest discover -s tests -p test_sort.py -v
```

入门版总要跑完所有轮次。正式版在已有序时只比较一轮，最好时间 O(n)，平均和最差 O(n²)。原地排序需要 O(1) 额外空间，以上假设取比较字段的成本为常数，不计演示打印。

## 用三句话讲给对方听

I compare two neighbors. If the left number is bigger, I swap them.

我比较相邻的两个数。如果左边更大，我就交换它们。

After each pass, the largest remaining number moves to the end of the unsorted part.

每轮结束，剩余数字里最大的一个会到未排序部分的末尾。

If there are no swaps in a pass, I stop early. Equal values keep their original order.

如果一整轮都没有交换，我就提前结束。相等元素会保持原来的顺序。
