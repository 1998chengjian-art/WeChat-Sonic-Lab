"""PyCharm → Run. 面试官给新数据时，只改 numbers 这一行。"""
from bubble_sort import bubble_sort, duration_of


if __name__ == "__main__":
    numbers = [4, 2, 3, 1]

    print("1. Ascending  升序，逐轮展示")
    print("Input ", numbers)
    ascending = numbers.copy()
    bubble_sort(ascending, trace=True)
    print("Result", ascending)

    print("\n2. Descending  降序，从同一组原始数据开始")
    descending = numbers.copy()
    bubble_sort(descending, descending=True, trace=True)
    print("Result", descending)

    print("\n3. Already sorted  第一轮没有交换就结束")
    bubble_sort([1, 2, 3, 4], trace=True)

    print("\n4. Stable sort  按耗时排序，A 和 C 耗时相同")
    cases = [
        {"case": "A", "duration": 3},
        {"case": "B", "duration": 1},
        {"case": "C", "duration": 3},
    ]
    print("Input ", [(item["case"], item["duration"]) for item in cases])
    bubble_sort(cases, key=duration_of)
    print("Result", [(item["case"], item["duration"]) for item in cases])
    print("A still comes before C.  同为 3 秒，A 仍在 C 前面。")
