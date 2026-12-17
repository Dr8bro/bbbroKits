# -*- coding: utf-8 -*-
"""sortTrace — 六种排序算法的纯 numpy/stdlib 逐步快照核心。

build_run() 在工作线程中一次性生成完整帧序列。每帧都是不可变快照，播放、
步进与拖动只按下标取帧，不重新执行排序，也不依赖 Tk/matplotlib。
"""
"""sortTraceCore — 六种排序算法的纯 numpy/stdlib 逐步快照实现。"""
from dataclasses import dataclass
import math
from typing import Tuple

import numpy as np


MIN_SIZE = 2
MAX_SIZE = 80


ALGORITHM_KEYS = ('bubble', 'selection', 'insertion', 'quick', 'merge', 'heap')


@dataclass(frozen=True)
class Frame:
    """一个动画时刻的完整状态；values 底层为不可变 bytes。"""

    algorithm: str
    index: int
    total_steps: int
    values: np.ndarray
    active_indices: Tuple[int, ...]
    sorted_indices: Tuple[int, ...]
    comparisons: int
    writes: int
    operation: str
    operation_kind: str

    @property
    def comparison_count(self):
        return self.comparisons

    @property
    def write_count(self):
        return self.writes

    @property
    def frozen_indices(self):
        """已标记下标中，当前值已处于全局最终位置的子集。"""
        target = np.sort(self.values)
        return tuple(i for i in self.sorted_indices
                     if self.values[i] == target[i])


@dataclass(frozen=True)
class SortRun:
    """预计算完成的一次排序；frames 是共享的不可变帧元组。"""

    algorithm: str
    initial_values: Tuple[float, ...]
    frames: Tuple[Frame, ...]

    @property
    def total_steps(self):
        return len(self.frames) - 1

    @property
    def final_values(self):
        return self.frames[-1].values


def available_algorithms():
    """返回稳定的算法键顺序，可直接作为 Combobox 的数据源。"""
    return ALGORITHM_KEYS


def _validate_values(values):
    if isinstance(values, (str, bytes)) or np.isscalar(values):
        raise ValueError('数组必须是一维数值序列')
    try:
        raw = np.asarray(values)
    except (TypeError, ValueError) as exc:
        raise ValueError('数组必须是一维数值序列') from exc
    if raw.ndim != 1:
        raise ValueError('数组必须是一维数值序列')
    if raw.dtype.kind not in 'iuf':
        raise ValueError('数组元素必须是有限实数')
    if not MIN_SIZE <= raw.size <= MAX_SIZE:
        raise ValueError(f'数组长度必须在 {MIN_SIZE}–{MAX_SIZE} 之间')
    try:
        result = np.array(raw, dtype=np.float64, copy=True)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('数组元素必须是有限实数') from exc
    if not np.all(np.isfinite(result)):
        raise ValueError('数组元素必须是有限实数')
    return result


def _format_value(value):
    value = float(value)
    return str(int(value)) if value.is_integer() else f'{value:.8g}'


class _Trace:
    """排序引擎与快照记录器；所有下标在写入前统一检查。"""

    def __init__(self, values, algorithm):
        self.a = [float(v) for v in values]
        self.n = len(self.a)
        self.algorithm = algorithm
        self.comparisons = 0
        self.writes = 0
        self._frames = []

    def _index(self, index):
        if not isinstance(index, (int, np.integer)):
            raise IndexError('数组下标必须是整数')
        index = int(index)
        if not 0 <= index < self.n:
            raise IndexError(f'数组下标越界：{index}')
        return index

    def _snapshot(self, active=(), sorted_indices=(), operation='', kind='compare'):
        active = tuple(sorted(set(int(self._index(i)) for i in active)))
        sorted_indices = tuple(sorted(set(int(self._index(i)) for i in sorted_indices)))
        # 从 bytes 创建数组，连 writeable 标志也不能被调用者重新打开。
        values = np.frombuffer(np.asarray(self.a, dtype=np.float64).tobytes(),
                               dtype=np.float64)
        total = len(self._frames) - 1
        self._frames.append(Frame(
            algorithm=self.algorithm, index=total + 1,
            total_steps=total + 1, values=values,
            active_indices=active, sorted_indices=sorted_indices,
            comparisons=self.comparisons, writes=self.writes,
            operation=operation, operation_kind=kind))

    def compare(self, i, j):
        i, j = self._index(i), self._index(j)
        self.comparisons += 1
        left, right = self.a[i], self.a[j]
        self._snapshot(
            (i, j), operation=(
                f'比较 a[{i}]={_format_value(left)} 与 '
                f'a[{j}]={_format_value(right)}'), kind='compare')
        return (left > right) - (left < right)

    def swap(self, i, j):
        i, j = self._index(i), self._index(j)
        self.a[i], self.a[j] = self.a[j], self.a[i]
        self.writes += 2
        self._snapshot(
            (i, j), operation=(
                f'交换 a[{i}]={_format_value(self.a[i])} 与 '
                f'a[{j}]={_format_value(self.a[j])}'), kind='swap')

    def write(self, i, value):
        i = self._index(i)
        self.a[i] = float(value)
        self.writes += 1
        self._snapshot((i,), operation=(
            f'写入 a[{i}] ← {_format_value(self.a[i])}'), kind='write')

    def write_range(self, start, values):
        """整段写回后记录一帧，避免归并中途出现重复/丢失的瞬时数组。"""
        start = self._index(start)
        values = tuple(float(value) for value in values)
        end = start + len(values) - 1
        self._index(end)
        for offset, value in enumerate(values):
            self.a[start + offset] = value
        self.writes += len(values)
        active = (start,) if start == end else (start, end)
        self._snapshot(
            active, operation=(
                f'归并写回 [{start}, {end}]（{len(values)} 次写入）'),
            kind='write')

    def mark_sorted(self, indices, operation, kind='mark'):
        self._snapshot(sorted_indices=indices, operation=operation, kind=kind)

    def finish(self, sorted_indices=None):
        if sorted_indices is None:
            sorted_indices = range(self.n)
        self._snapshot(sorted_indices=sorted_indices, operation='排序完成', kind='done')


def _bubble(t):
    n = t.n
    for end in range(n - 1, 0, -1):
        swapped = False
        for j in range(end):
            if t.compare(j, j + 1) > 0:
                t.swap(j, j + 1)
                swapped = True
        if not swapped:
            t.mark_sorted(range(n), '本轮无交换，提前结束', 'mark')
            t.finish()
            return
        t.mark_sorted(range(end, n), f'区间 [{end}, {n - 1}] 已定位')
    t.finish()


def _selection(t):
    n = t.n
    for i in range(n - 1):
        minimum = i
        for j in range(i + 1, n):
            if t.compare(j, minimum) < 0:
                minimum = j
        if minimum != i:
            t.swap(i, minimum)
        t.mark_sorted(range(i + 1), f'区间 [0, {i}] 已定位')
    t.finish()


def _insertion(t):
    n = t.n
    for i in range(1, n):
        j = i
        while j > 0:
            if t.compare(j - 1, j) <= 0:
                break
            t.swap(j - 1, j)
            j -= 1
        t.mark_sorted(range(i + 1), f'有序前缀 [0, {i}]')
    t.finish()


def _quick(t):
    def sort(lo, hi, frozen):
        if lo >= hi:
            return frozen
        pivot = hi
        boundary = lo
        for j in range(lo, hi):
            if t.compare(j, pivot) < 0:
                if boundary != j:
                    t.swap(boundary, j)
                boundary += 1
        if boundary != pivot:
            t.swap(boundary, pivot)
        frozen = tuple(sorted(set(frozen) | {boundary}))
        t.mark_sorted(frozen, f'基准 a[{boundary}] 已定位')
        frozen = sort(lo, boundary - 1, frozen)
        return sort(boundary + 1, hi, frozen)

    sort(0, t.n - 1, ())
    t.finish()


def _merge(t):
    def sort(lo, hi, frozen):
        if hi - lo < 1:
            return frozen
        mid = (lo + hi) // 2
        frozen = sort(lo, mid, frozen)
        frozen = sort(mid + 1, hi, frozen)
        left = t.a[lo:mid + 1]
        right = t.a[mid + 1:hi + 1]
        merged = []
        i = j = 0
        while i < len(left) and j < len(right):
            # 写回前主数组仍保持原排列，可直接按源下标记录比较。
            # 相等时取左支，保证归并稳定。
            if t.compare(lo + i, mid + 1 + j) <= 0:
                merged.append(left[i])
                i += 1
            else:
                merged.append(right[j])
                j += 1
        merged.extend(left[i:])
        merged.extend(right[j:])
        t.write_range(lo, merged)
        if lo == 0:
            frozen = tuple(sorted(set(frozen) | set(range(hi + 1))))
            t.mark_sorted(frozen, f'有序前缀 [0, {hi}]')
        return frozen

    sort(0, t.n - 1, ())
    t.finish()


def _heap(t):
    n = t.n

    def sift(root, end):
        while True:
            left = 2 * root + 1
            if left >= end:
                return
            right = left + 1
            child = left
            if right < end and t.compare(right, left) > 0:
                child = right
            if t.compare(root, child) >= 0:
                return
            t.swap(root, child)
            root = child

    for root in range(n // 2 - 1, -1, -1):
        sift(root, n)
    t.mark_sorted((), '大顶堆建立完成', 'mark')
    for end in range(n - 1, 0, -1):
        t.swap(0, end)
        t.mark_sorted(range(end, n), f'区间 [{end}, {n - 1}] 已定位')
        sift(0, end)
    t.finish()


_ENGINES = {
    'bubble': _bubble,
    'selection': _selection,
    'insertion': _insertion,
    'quick': _quick,
    'merge': _merge,
    'heap': _heap,
}


def build_run(values, algorithm):
    """验证输入并预计算完整排序轨迹；结果可安全传给 UI 线程。"""
    if not isinstance(algorithm, str):
        raise ValueError('算法名称必须是字符串')
    key = algorithm.strip().lower()
    if key not in _ENGINES:
        raise ValueError('未知排序算法：' + algorithm)
    array = _validate_values(values)
    trace = _Trace(array, key)
    trace._snapshot(operation='初始数组', kind='initial')
    _ENGINES[key](trace)
    frames = tuple(trace._frames)
    # 所有帧共享同一个总步数，且最后一项必然是完整终态。
    for index, frame in enumerate(frames):
        object.__setattr__(frame, 'index', index)
        object.__setattr__(frame, 'total_steps', len(frames) - 1)
    if not np.array_equal(frames[-1].values, np.sort(array)):
        raise AssertionError(f'{key} 终态不正确')
    return SortRun(key, tuple(float(v) for v in array), frames)


def frame(run, index):
    """O(1) 取帧；越界和负数下标均明确报错，由调用方决定夹取策略。"""
    if not isinstance(run, SortRun):
        raise TypeError('run 必须是 build_run() 返回的 SortRun')
    if not isinstance(index, (int, np.integer)):
        raise TypeError('帧下标必须是整数')
    index = int(index)
    if not 0 <= index < len(run.frames):
        raise IndexError(f'帧下标越界：{index}，有效范围 0–{run.total_steps}')
    return run.frames[index]


def _self_test():
    checks = []

    def check(ok, label):
        if not ok:
            raise AssertionError(label)
        checks.append(label)

    check(available_algorithms() == ('bubble', 'selection', 'insertion',
                                     'quick', 'merge', 'heap'), '六个算法按约定顺序')

    invalid_values = [
        [], [1], list(range(81)), '1,2,3', 3, [[1, 2], [3, 4]],
        [1, float('nan')], [1, float('inf')], [True, False], ['1', '2'],
        [1, 2j],
    ]
    for bad in invalid_values:
        try:
            build_run(bad, 'bubble')
        except ValueError:
            pass
        else:
            raise AssertionError(f'非法数组未拒绝：{bad!r}')
    check(True, '非法数组拒绝')
    for bad in ('unknown', '', None, 3):
        try:
            build_run([2, 1], bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f'非法算法未拒绝：{bad!r}')
    check(True, '非法算法拒绝')

    cases = {
        'mixed': [5, -3, 8, 0, 5, -1, 2, 2, 9, -7],
        'duplicates': [3, -1, 3, 0, -1, 2, 2, 3],
        'negative': [-9, -2, -8, -1, -5, -2, -7],
        'reverse': list(range(12, 0, -1)),
        'sorted': list(range(10)),
        'two': [2, 1],
        'eighty': list(range(79, -1, -1)),
    }
    previous = {}
    for key in available_algorithms():
        for case_name, values in cases.items():
            run = build_run(values, key)
            expected = np.sort(np.asarray(values, dtype=float))
            check(isinstance(run.frames, tuple) and run.total_steps >= 1,
                  f'{key}/{case_name} 帧序列')
            check(run.total_steps == len(run.frames) - 1 and
                  frame(run, 0).index == 0 and
                  frame(run, run.total_steps).index == run.total_steps,
                  f'{key}/{case_name} 单调帧下标')
            check(np.array_equal(frame(run, 0).values, values) and
                  frame(run, 0).comparisons == 0 and
                  frame(run, 0).writes == 0,
                  f'{key}/{case_name} 初始状态')
            check(np.array_equal(frame(run, run.total_steps).values, expected) and
                  tuple(frame(run, run.total_steps).sorted_indices) == tuple(range(len(values))),
                  f'{key}/{case_name} 终态有序且全部定位')
            check(frame(run, run.total_steps).operation_kind == 'done' and
                  not frame(run, run.total_steps).active_indices,
                  f'{key}/{case_name} 终态读数')
            last_c = last_w = 0
            for f in run.frames:
                check(f.total_steps == run.total_steps and
                      f.algorithm == key and f.values.shape == (len(values),),
                      f'{key}/{case_name} 帧元数据')
                check(not f.values.flags.writeable and
                      np.array_equal(np.sort(f.values), expected),
                      f'{key}/{case_name} 不可变数组与排列保持')
                check(all(0 <= i < len(values) for i in
                          f.active_indices + f.sorted_indices),
                      f'{key}/{case_name} 高亮下标边界')
                check(len(set(f.active_indices)) == len(f.active_indices) and
                      len(set(f.sorted_indices)) == len(f.sorted_indices) and
                      not set(f.active_indices) & set(f.sorted_indices),
                      f'{key}/{case_name} 高亮互斥')
                ordered_runs = []
                for i in f.sorted_indices:
                    if ordered_runs and i == ordered_runs[-1][-1] + 1:
                        ordered_runs[-1].append(i)
                    else:
                        ordered_runs.append([i])
                check(all(np.all(np.diff(f.values[indices]) >= 0)
                          for indices in ordered_runs),
                      f'{key}/{case_name} 已标记区间内部有序')
                prefix = 0
                while prefix in f.sorted_indices:
                    prefix += 1
                check(tuple(f.sorted_indices[:prefix]) == tuple(range(prefix)),
                      f'{key}/{case_name} 已定位前缀正确')
                check(f.comparisons >= last_c and f.writes >= last_w,
                      f'{key}/{case_name} 计数器单调')
                last_c, last_w = f.comparisons, f.writes
            check(run.frames[-1].comparisons >= len(values) - 1 and
                  run.frames[-1].writes >= 0,
                  f'{key}/{case_name} 计数器有效')
            signature = tuple((f.values.tobytes(), f.active_indices,
                               f.sorted_indices, f.comparisons, f.writes,
                               f.operation, f.operation_kind) for f in run.frames)
            run2 = build_run(values, key)
            check(signature == tuple((f.values.tobytes(), f.active_indices,
                                      f.sorted_indices, f.comparisons, f.writes,
                                      f.operation, f.operation_kind)
                                     for f in run2.frames),
                  f'{key}/{case_name} 确定性重复运行')
            if case_name in ('reverse', 'two'):
                previous[(key, case_name)] = (run.total_steps,
                                               run.frames[-1].comparisons,
                                               run.frames[-1].writes)

    # 已排序冒泡应提前结束，且不发生写入。
    early = build_run(list(range(20)), 'bubble')
    check(early.frames[-1].writes == 0 and
          early.frames[-1].comparisons == 19 and
          any('提前结束' in f.operation for f in early.frames), '冒泡提前结束')
    check(previous[('bubble', 'two')][2] == 2 and
          previous[('selection', 'two')][2] == 2 and
          previous[('insertion', 'two')][2] == 2 and
          previous[('quick', 'two')][2] == 2, '两元素逆序交换计数')
    check(previous[('merge', 'two')][2] == 2, '归并写回计数')

    run = build_run([3, 1, 2], ' BUBBLE ')
    check(run.algorithm == 'bubble', '算法名规范化')
    for bad in (-1, run.total_steps + 1, 1.5, '1'):
        try:
            frame(run, bad)
        except (IndexError, TypeError):
            pass
        else:
            raise AssertionError(f'非法帧下标未拒绝：{bad!r}')
    check(True, '帧下标边界')
    try:
        run.algorithm = 'heap'
    except (AttributeError, TypeError):
        pass
    else:
        raise AssertionError('SortRun 可被修改')
    try:
        frame(run, 0).values[0] = 99
    except ValueError:
        pass
    else:
        raise AssertionError('帧数组可被修改')
    check(True, '快照不可变')

    # 快速排序的基准可形成非前缀定位区，其余算法的定位区应保持前缀/后缀。
    quick = build_run([3, 1, 4, 2, 5, 0, 7, 6], 'quick')
    check(any(f.sorted_indices and tuple(f.sorted_indices) != tuple(range(len(f.sorted_indices)))
              for f in quick.frames), '快速排序显示散点基准定位')
    heap = build_run(list(range(10, 0, -1)), 'heap')
    check(any(f.sorted_indices and tuple(f.sorted_indices) ==
              tuple(range(10 - len(f.sorted_indices), 10)) for f in heap.frames),
          '堆排序显示后缀定位')
    check(math.isfinite(float(build_run([1.5, -2.25, 0.0], 'merge').final_values[0])),
          '浮点数输入')
    print(f'SORTTRACE_SELFTEST_OK {len(checks)}')


if __name__ == '__main__':
    _self_test()
