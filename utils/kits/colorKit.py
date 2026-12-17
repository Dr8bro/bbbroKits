"""colorKit — 与领域无关的分段颜色插值工具。"""

from bisect import bisect_right


def piecewise_rgb(value, stops, colors, *, max_value=255, gamma=1.0,
                  fades=()):
    """在 stops/colors 定义的色标上取值；fades 为 (起点, 终点, 起透明度, 止透明度)。"""
    if value < stops[0] or value >= stops[-1]:
        return (0, 0, 0)
    index = min(len(stops) - 1, max(1, bisect_right(stops, value)))
    start, end = stops[index - 1], stops[index]
    ratio = (value - start) / (end - start)
    left, right = colors[index - 1], colors[index]
    rgb = tuple(a + (b - a) * ratio for a, b in zip(left, right))
    alpha = 1.0
    for fade_start, fade_end, alpha_start, alpha_end in fades:
        if fade_start <= value <= fade_end:
            ratio = (value - fade_start) / (fade_end - fade_start)
            alpha = alpha_start + (alpha_end - alpha_start) * ratio
            break
    return tuple(int(round(max_value * (channel * alpha) ** gamma))
                 for channel in rgb)
