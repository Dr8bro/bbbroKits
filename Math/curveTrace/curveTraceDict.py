# -*- coding: utf-8 -*-
"""curveTraceDict — 曲线目录、工具声明与界面配置。

Parameter/Preset 模型和 make_frame() 由 curveTraceCore 提供；本模块用它们
构造具名预设、默认参数、类别、帮助文案和 Manager 工具信息。配置自检依赖
PRESETS，与 Core 的纯数学自测分开，避免核心反向依赖目录。
"""
import math

import numpy as np

from curveTraceCore import Parameter, Preset, available_engines, make_frame


TOOL_INFO = {
    'desc': '曲线生成演示：33 种参数曲线逐点绘制，并显示焦点、切线、滚动圆等构造',
    'features': ['12 类 33 个准确预设', '播放/步进/拖动进度展示逐点生成',
                 '完整曲线参考与当前几何构造层', '极坐标圆锥互变、双纽线距离恒等式与包络线',
                 '包络生成线整族叠加', '笛卡尔/极坐标及固定/手动坐标范围'],
    'requires': ['numpy'],
}


TEXT = {
    'title': 'curveTrace — 参数曲线生成演示',
    'window': ('每个预设直接绑定对应数学引擎。蓝色细线是完整参考轨迹，'
               '粗蓝线是当前已生成部分，橙色线段显示当前几何构造。'
               '「极坐标圆锥互变」用播放进度控制离心率 e；新增螺线、双纽线、'
               '阿波罗尼斯圆和包络线均显示随当前点移动的生成机制。'
               '包络线预设可开启「包络线叠加」，显示整族切线或滑梯。'),
    'help_title': '曲线演示说明',
    'settings': ('t 是曲线参数；极坐标曲线使用 θ，单位仍为弧度。'
                 '采样点数决定完整曲线的精细程度，播放始终显示 240 个进度帧。'),
    'settings_title': '生成设置帮助',
    'animation_steps': 240,
    'progress_steps': 1000,
    'speed_max': 60,
    'speed_default': 30,
    'speed_label': '速度(帧/秒):',
    'selection': ' 曲线选择 ',
    'selection_hint': '按曲线族选择准确预设',
    'select_labels': ('曲线族', '预设'),
    'parameters': ' 数学参数 ',
    'apply': '应用参数',
    'generation': ' 生成设置 ',
    'domain_rows': (('t0', '起点 t₀'), ('t1', '终点 t₁'), ('samples', '采样点数')),
    'domain_label': '参数域说明',
    'display': ' 显示与坐标 ',
    'full': '完整参考曲线',
    'construct': '当前几何构造',
    'envelope': '包络线叠加',
    'auto': '自动坐标范围',
    'restore_auto': '恢复自动范围',
    'info_title': ' 当前生成状态 ',
    'display_defaults': {'full': True, 'construct': True, 'envelope': False, 'auto': True},
    'envelope_family': '包络线',
    'status': 't = {t:.6g}    进度 {progress:.1%}\n已生成 {count} / {total} 点\n{text}',
    'custom': '自定义',
    'errors': {
        'title': '参数错误',
        'number': '{label} 不是合法数字',
        'finite': '{label} 必须是有限数值',
        'domain': '起点必须小于终点',
        'samples_integer': '采样点数必须是整数',
        'samples_range': '采样点数必须在 2–20000 之间',
        'bounds_title': '坐标范围错误',
        'bounds_order': '最小值必须小于最大值',
        'compute_title': '绘图计算失败',
    },
}


def _p(key, label, default, rule='real'):
    return Parameter(key, label, float(default), rule)


PRESETS = (
    Preset('圆', '圆锥曲线', 'circle', 'x² + y² = r²',
           '半径为 r 的圆；焦点退化为圆心。', (_p('r', '半径 r', 1, 'positive'),),
           0, 2 * math.pi),
    Preset('椭圆', '圆锥曲线', 'ellipse', 'x²/a² + y²/b² = 1',
           '到两焦点距离之和恒为 2 max(a,b)。',
           (_p('a', '半轴 a', 5, 'positive'), _p('b', '半轴 b', 3, 'positive')),
           0, 2 * math.pi),
    Preset('双曲线（右支）', '圆锥曲线', 'hyperbola', 'x²/a² - y²/b² = 1',
           '绘制右支；到两焦点距离之差的绝对值为 2a。',
           (_p('a', '实半轴 a', 4, 'positive'), _p('b', '虚半轴 b', 2, 'positive')),
           -3, 3),
    Preset('抛物线', '圆锥曲线', 'parabola', 'y² = 2px',
           '到焦点与准线的距离相等。', (_p('p', '焦准距参数 p', 1, 'positive'),),
           -3, 3),

    Preset('摆线', '摆线类', 'trochoid', 'x=r₂t-r₁sin t, y=r₂-r₁cos t',
           '动圆沿直线滚动，圆周上一点的轨迹。',
           (_p('r1', '点半径 r₁', 1, 'positive'), _p('r2', '滚圆半径 r₂', 1, 'positive')),
           0, 4 * math.pi),
    Preset('短幅摆线', '摆线类', 'trochoid', 'x=r₂t-r₁sin t, y=r₂-r₁cos t',
           '追踪点位于滚动圆内部（r₁<r₂）。',
           (_p('r1', '点半径 r₁', 1, 'positive'), _p('r2', '滚圆半径 r₂', 2, 'positive')),
           0, 4 * math.pi),
    Preset('长幅摆线', '摆线类', 'trochoid', 'x=r₂t-r₁sin t, y=r₂-r₁cos t',
           '追踪点位于滚动圆外部（r₁>r₂）。',
           (_p('r1', '点半径 r₁', 2, 'positive'), _p('r2', '滚圆半径 r₂', 1, 'positive')),
           0, 4 * math.pi),

    Preset('圆的渐开线', '圆摆线', 'involute',
           'x=a(cos t+t sin t), y=a(sin t-t cos t)',
           '绷紧的线从圆周展开时端点的真实轨迹；切线段恒与半径垂直。',
           (_p('a', '基圆半径 a', 1, 'positive'),), 0, 4 * math.pi),
    Preset('心脏线', '圆摆线', 'rolling', 'x=(a+b)cos t-b cos((a+b)t/b)',
           '两圆外切滚动，b=a 时形成心脏线。',
           (_p('a', '定圆半径 a', 1, 'positive'), _p('b', '动圆半径 b>0', 1, 'nonzero')),
           0, 2 * math.pi),
    Preset('肾脏线', '圆摆线', 'rolling', 'x=(a+b)cos t-b cos((a+b)t/b)',
           'b=a/2 的三尖外摆线，又称肾脏线。',
           (_p('a', '定圆半径 a', 2, 'positive'), _p('b', '动圆半径 b>0', 1, 'nonzero')),
           0, 2 * math.pi),
    Preset('四尖外摆线', '圆摆线', 'rolling', 'x=(a+b)cos t-b cos((a+b)t/b)',
           'b=a/3 的四尖外摆线。',
           (_p('a', '定圆半径 a', 3, 'positive'), _p('b', '动圆半径 b>0', 1, 'nonzero')),
           0, 2 * math.pi),
    Preset('长幅外摆线', '圆摆线', 'rolling', 'x=(a+b)cos t-b cos((a+b)t/b)',
           '动圆大于定圆（b>a），需两个周期闭合。',
           (_p('a', '定圆半径 a', 1, 'positive'), _p('b', '动圆半径 b>0', 2, 'nonzero')),
           0, 4 * math.pi),
    Preset('三角内摆线', '圆摆线', 'rolling', 'x=(a+b)cos t-b cos((a+b)t/b)',
           '动圆在定圆内滚动，b=-a/3 时形成三尖内摆线。',
           (_p('a', '定圆半径 a', 3, 'positive'), _p('b', '动圆半径 b<0', -1, 'nonzero')),
           0, 2 * math.pi),
    Preset('星形线', '圆摆线', 'rolling', 'x=(a+b)cos t-b cos((a+b)t/b)',
           'b=-a/4 的四尖内摆线，满足 x^(2/3)+y^(2/3)=a^(2/3)。',
           (_p('a', '定圆半径 a', 4, 'positive'), _p('b', '动圆半径 b<0', -1, 'nonzero')),
           0, 2 * math.pi),
    Preset('五尖内摆线', '圆摆线', 'rolling', 'x=(a+b)cos t-b cos((a+b)t/b)',
           'b=-a/5 的五尖内摆线。',
           (_p('a', '定圆半径 a', 5, 'positive'), _p('b', '动圆半径 b<0', -1, 'nonzero')),
           0, 2 * math.pi),
    Preset('六尖内摆线', '圆摆线', 'rolling', 'x=(a+b)cos t-b cos((a+b)t/b)',
           'b=-a/6 的六尖内摆线。',
           (_p('a', '定圆半径 a', 6, 'positive'), _p('b', '动圆半径 b<0', -1, 'nonzero')),
           0, 2 * math.pi),

    Preset('极坐标椭圆', '极坐标圆锥', 'polar_conic', 'r=p/(1-e cos θ)',
           '焦点在原点、离心率 0<e<1。',
           (_p('p', '半通径 p', 1, 'positive'), _p('e', '离心率 e', .5, 'real')),
           0, 2 * math.pi, projection='polar', equal=False),
    Preset('极坐标双曲线', '极坐标圆锥', 'polar_conic', 'r=p/(1-e cos θ)',
           '离心率 e>1；分母过零处断开，避免跨越渐近线连线。',
           (_p('p', '半通径 p', 1, 'positive'), _p('e', '离心率 e', 1.5, 'real')),
           0, 2 * math.pi, projection='polar', equal=False),
    Preset('极坐标抛物线', '极坐标圆锥', 'polar_conic', 'r=p/(1-cos θ)',
           '离心率 e=1；准线为 x=p。',
           (_p('p', '半通径 p', 1, 'positive'), _p('e', '离心率 e', 1, 'real')),
           0, 2 * math.pi, projection='polar', equal=False),
    Preset('极坐标圆锥互变', '极坐标圆锥', 'polar_conic_morph',
           'r=p/(1-e cos θ), e: 0→2',
           '播放时离心率从 0 增至 2，连续展示圆、椭圆、抛物线与双曲线。',
           (_p('p', '半通径 p', 1, 'positive'),
            _p('emax', '终止离心率 e_max', 2, 'real')),
           0, 2 * math.pi, projection='polar', equal=False),

    Preset('箕舌线', '箕舌线', 'witch', 'y=8a³/(x²+4a²), x=2a tan t',
           '由圆与切线构造的钟形曲线，y=2a cos²t。',
           (_p('a', '尺度 a', 2, 'positive'),), -1.45, 1.45),
    Preset('三瓣玫瑰', '玫瑰线', 'rose', 'r=cos(3θ)',
           'k=3，三瓣玫瑰线。', (_p('k', '瓣参数 k', 3, 'positive_int'),),
           0, 2 * math.pi, projection='polar', equal=False),
    Preset('四瓣玫瑰', '玫瑰线', 'rose', 'r=cos(2θ)',
           'k=2，四瓣玫瑰线。', (_p('k', '瓣参数 k', 2, 'positive_int'),),
           0, 2 * math.pi, projection='polar', equal=False),
    Preset('五瓣玫瑰', '玫瑰线', 'rose', 'r=cos(5θ)',
           'k=5，五瓣玫瑰线。', (_p('k', '瓣参数 k', 5, 'positive_int'),),
           0, 2 * math.pi, projection='polar', equal=False),
    Preset('利萨如 3:2', '利萨如', 'lissajous', 'x=sin(at+δ), y=sin(bt)',
           '两个正交简谐振动的合成，默认频率比 3:2。',
           (_p('a', 'X 频率 a', 3, 'positive'), _p('b', 'Y 频率 b', 2, 'positive'),
            _p('delta', '相位 δ', math.pi / 2, 'real')),
           0, 2 * math.pi, equal=False),
    Preset('利萨如 1:1', '利萨如', 'lissajous', 'x=sin(at+δ), y=sin(bt)',
           '同频正交振动；δ=π/2 时退化为椭圆。',
           (_p('a', 'X 频率 a', 1, 'positive'), _p('b', 'Y 频率 b', 1, 'positive'),
            _p('delta', '相位 δ', math.pi / 2, 'real')),
           0, 2 * math.pi, equal=False),
    Preset('阿基米德螺线', '螺线类', 'archimedean', 'r=a+bθ',
           '极径与极角成线性关系；当前同心弧长 bθ 等于极径增量。',
           (_p('a', '起始半径 a', 1, 'positive'),
            _p('b', '每弧度增长 b', .18, 'positive')),
           0, 4 * math.pi, equal=False),
    Preset('等角螺线', '螺线类', 'logarithmic', 'r=r₀ exp(bθ)',
           '切线与极径的夹角恒定，又称对数螺线。',
           (_p('r0', '起始半径 r₀', 1, 'positive'),
            _p('b', '增长系数 b', .14, 'nonzero')),
           0, 4 * math.pi, equal=False),
    Preset('伯努利双纽线', '双纽线', 'lemniscate',
           'x=a cos t/(1+sin²t), y=a sin t cos t/(1+sin²t)',
           '焦点为 (±a,0)，任一点满足 r₁²r₂²+r⁴=a⁴。',
           (_p('a', '焦点距 a', 2, 'positive'),), 0, 2 * math.pi),
    Preset('阿波罗尼斯圆', '阿波罗尼斯圆', 'apollonius', '|PA|/|PB|=k',
           '到两定点距离之比恒为 k；内外分点连线为直径。',
           (_p('k', '距离比 k', 2, 'real'),), 0, 2 * math.pi),
    Preset('抛物线切线包络', '包络线', 'parabola_envelope', 'y=x², y=2tx-t²',
           '切线随 t 平移，其轨迹包络出抛物线；切点始终为 (t,t²)。',
           (), -2.4, 2.4, equal=False),
    Preset('滑梯星形线包络', '包络线', 'ladder_envelope',
           'x=a cos³t, y=a sin³t',
           '定长滑梯两端沿坐标轴滑动，各位置直线的包络为星形线。',
           (_p('a', '滑梯长度 a', 3, 'positive'),), 0, 2 * math.pi),
    Preset('蔓叶线', '蔓叶线', 'cissoid', 'x=a sin³t/cos t, y=a sin²t',
           'X/Y 已交换：构造圆位于 y 轴，以 y=a 为水平渐近线。',
           (_p('a', '尺度 a', 1.2, 'positive'),), -1.1, 1.1, equal=False),
)

PRESET_BY_NAME = {p.name: p for p in PRESETS}
FAMILIES = tuple(dict.fromkeys(p.family for p in PRESETS))


def validate_config():
    """验证目录完整注册 Core 引擎，且界面配置键齐全。"""
    if tuple(dict.fromkeys(p.engine for p in PRESETS)) != available_engines():
        raise AssertionError('预设目录必须按 Core 的稳定引擎键顺序完整注册')
    if len(PRESET_BY_NAME) != len(PRESETS):
        raise AssertionError('预设名称必须唯一')
    required_text = {'title', 'window', 'help_title', 'settings',
                     'settings_title', 'animation_steps', 'progress_steps',
                     'speed_max', 'speed_default', 'speed_label'}
    if not required_text <= TEXT.keys():
        raise AssertionError('界面帮助文案或播放默认配置缺失')


def _config_selftest():
    """检查具体预设目录、默认参数、帧行为和构造层，返回检查数。"""
    validate_config()
    checks = []

    def check(ok, label):
        if not ok:
            raise AssertionError(label)
        checks.append(label)

    point_layers = {
        'circle': ('半径', 1),
        'ellipse': ('焦点连线', 1),
        'hyperbola': ('焦点连线', 1),
        'parabola': ('等距构造', 1),
        'trochoid': ('半径', 1),
        'involute': ('展开切线段', 1),
        'rolling': ('动圆半径', 1),
        'polar_conic': ('极径', 1),
        'polar_conic_morph': ('极径', 1),
        'witch': ('中点构造', None),
        'rose': ('极径', 1),
        'lissajous': ('X 投影', 1),
        'archimedean': ('极径', 1),
        'logarithmic': ('极径', 1),
        'lemniscate': ('焦点连线', 1),
        'apollonius': ('焦点连线', 1),
        'parabola_envelope': ('滑动切线', None),
        'ladder_envelope': ('滑动梯子', None),
        'cissoid': ('生成射线', None),
    }

    check(len(PRESETS) == 33 and len(PRESET_BY_NAME) == 33, '33 个唯一预设')
    check(len(FAMILIES) == 12, '12 个曲线类别')
    for preset in PRESETS:
        params = {s.key: s.default for s in preset.params}
        f0 = make_frame(preset, params, 0)
        fm = make_frame(preset, params, .37)
        f1 = make_frame(preset, params, 1)
        check((f0.count, fm.count, f1.count) == (1, round((preset.samples - 1) * .37) + 1,
                                                preset.samples),
              f'{preset.name} 进度与点数')
        check(np.isfinite(f1.point_x) and np.isfinite(f1.point_y),
              f'{preset.name} 终点有限')
        check(f0.bounds == fm.bounds == f1.bounds, f'{preset.name} 固定范围')
        check(any(not np.array_equal(a.x, b.x) or not np.array_equal(a.y, b.y)
                  for a, b in zip(fm.layers, f1.layers)),
              f'{preset.name} 构造层随进度变化')

    for preset in PRESETS:
        params = {s.key: s.default for s in preset.params}
        frame = make_frame(preset, params, .43, samples=257)
        label, index = point_layers[preset.engine]
        layer = next(item for item in frame.layers if item.label == label)
        if frame.projection == 'polar':
            theta = math.radians(frame.point_x)
            point = (frame.point_y * math.cos(theta),
                     frame.point_y * math.sin(theta))
        else:
            point = (frame.point_x, frame.point_y)
        if index is None:
            start = np.array([layer.x[0], layer.y[0]])
            end = np.array([layer.x[1], layer.y[1]])
            direction = end - start
            ratio = float(np.dot(np.asarray(point) - start, direction) /
                          np.dot(direction, direction))
            attached = (0 <= ratio <= 1 and
                        np.allclose(start + ratio * direction, point,
                                    rtol=1e-10, atol=1e-10))
        else:
            attached = np.allclose([layer.x[index], layer.y[index]], point,
                                   rtol=1e-10, atol=1e-10)
        check(attached, f'{preset.name} 构造层连接当前点')

    cissoid = PRESET_BY_NAME['蔓叶线']
    fciss = make_frame(cissoid, {'a': 1.5}, .43, samples=257)
    check(cissoid.formula.startswith('x=a sin³t/cos t, y=a sin²t') and
          any(layer.label == '渐近线 y=a' for layer in fciss.layers),
          '蔓叶线公式、构造圆方向与水平渐近线一致')
    return len(checks)


def _self_test():
    count = _config_selftest()
    print(f'CURVETRACE_DICT_SELFTEST_OK {count}')
    return count


if __name__ == '__main__':
    _self_test()
