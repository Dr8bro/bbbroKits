# -*- coding: utf-8 -*-
"""surfaceQuadricsDict — 曲面预设目录、工具元信息与 GUI 中文文案。

本模块只从 surfaceQuadricsCore 导入数据类型和 default_params，不导入兼容聚合入口。
Core 保持纯 NumPy 数学实现；字符串 key 到 Preset 的解析由 surfaceQuadrics 负责。
"""
from surfaceQuadricsCore import Parameter, Preset, default_params


__all__ = [
    'TOOL_INFO', 'HELP_TEXT', 'TEXT', 'Parameter', 'Preset', 'PRESETS', 'PRESET_BY_KEY',
    'FAMILIES', 'SURFACE_KEYS', 'default_params',
]


TOOL_INFO = {
    'desc': '二次曲面生成演示：11 种曲面与连续族形变，动态展示移动截面、母线和当前点',
    'features': ['球/椭球/锥/单叶/双叶/三类抛物面与三类柱面',
                 '截面 u + 截面内曲线 v 的真实参数化生成',
                 'k<0 双叶、k=0 锥、k>0 单叶的连续族滑块',
                 '完整参考网格、线框/半透明实体与构造开关',
                 '不可变帧快照、后台计算、自动/手动坐标范围'],
    'requires': ['numpy'],
}


HELP_TEXT = """蓝色实体/线框是当前已生成网格，浅蓝是完整参考网格。
橙色是随进度移动的截面，绿色虚线是随进度转动的母线/平移生成曲线，红点是当前点。

播放进度同时控制截面位置 u 和截面内参数 v，因此截面、母线、当前点与读数都会变化。
双叶双曲面在同一高度显示上下两个圆环，并从喉圆分别向外生成。
连续族形变：x²/a²+y²/b²−z²/c²=k。k<0 为双叶，k=0 为锥，k>0 为单叶。
k 滑块连续计算；k<0 时 |z|<c√(-k) 是禁止区域，绝不绘制或开平方。

坐标自动范围根据完整网格计算，播放时不跳动；也可关闭自动并填写 x/y/z 范围。
计算在后台线程执行，Tk 和 Matplotlib 更新只在 UI 线程进行。空格播放/暂停。"""

TEXT = {
    'title': 'surfaceQuadrics — 二次曲面生成演示',
    'help': HELP_TEXT,
    'help_title': '生成机制说明',
    'selection': ' 曲面选择 ',
    'parameters': ' 数学参数 ',
    'samples': '截面数:',
    'samples_default': '49',
    'apply': '应用参数',
    'family': ' 连续族 k ',
    'k_label': '形变 k',
    'k_default': .65,
    'k_step': .01,
    'k_presets': (('双叶 −1', -1.0), ('锥 0', 0.0), ('单叶 +1', 1.0)),
    'forbidden': 'k<0 禁止区：|z| < c√(−k)',
    'display': ' 显示与坐标 ',
    'display_options': (('完整参考网格', 'full'), ('生成构造', 'construct'),
                        ('半透明实体', 'solid')),
    'display_defaults': {'full': True, 'construct': True, 'solid': True, 'auto': True},
    'auto': '自动坐标范围',
    'restore_auto': '恢复自动范围',
    'info_title': ' 当前生成状态 ',
    'progress_steps': 1000,
    'speed_max': 60,
    'speed_default': 30,
    'compute_failed': '计算失败：{error}',
    'bounds_failed': '坐标范围错误：{error}',
    'legend': ('已生成网格', '完整参考', '移动截面', '母线/生成曲线', '当前点'),
    'status': '进度 {progress:.1%}　{name}\n{readout}\n{domain}',
    'errors': {
        'title': '参数错误',
        'samples': '截面数必须是 2–301 的整数',
        'bounds_order': '每个坐标的最小值必须小于最大值',
    },
}


def _p(key, label, default):
    return Parameter(key, label, float(default))


PRESETS = (
    Preset('sphere', '球面', '旋转曲面', 'sphere', 'x² + y² + z² = r²',
           '水平圆截面沿 z 平移；经线半圆绕 z 轴旋转。', (_p('a', '半径 r', 1.6),)),
    Preset('ellipsoid', '椭球面', '旋转曲面', 'ellipsoid',
           'x²/a² + y²/b² + z²/c² = 1',
           '水平椭圆截面沿 z 平移；经线椭圆绕 z 轴旋转。',
           (_p('a', '半轴 a', 2.0), _p('b', '半轴 b', 1.5), _p('c', '半轴 c', 1.25))),
    Preset('cone', '椭圆锥面', '旋转曲面', 'cone',
           'x²/a² + y²/b² − z²/c² = 0',
           '两条直线母线绕 z 轴旋转，截面圆/椭圆随高度缩放。',
           (_p('a', '底面半轴 a', 1.4), _p('b', '底面半轴 b', 1.1), _p('c', '半高 c', 1.5))),
    Preset('hyperboloid_one', '单叶双曲面', '双曲面', 'hyperboloid_one',
           'x²/a² + y²/b² − z²/c² = 1',
           '双曲线母线绕 z 轴旋转，最小截面位于 z=0。',
           (_p('a', '实半轴 a', 1.4), _p('b', '半轴 b', 1.1), _p('c', '半高 c', 1.2))),
    Preset('hyperboloid_two', '双叶双曲面', '双曲面', 'hyperboloid_two',
           'x²/a² + y²/b² − z²/c² = −1',
           '上下两片互不相连；同一高度同时显示两个圆环。',
           (_p('a', '半轴 a', 1.25), _p('b', '半轴 b', 1.0), _p('c', '半高 c', 1.3))),
    Preset('elliptic_paraboloid', '椭圆抛物面', '抛物面', 'elliptic_paraboloid',
           'z = c(x²/a² + y²/b²)',
           '抛物线生成截面沿 x 方向平移，截面内曲线也是抛物线。',
           (_p('a', 'x 尺度 a', 1.4), _p('b', 'y 尺度 b', 1.1), _p('c', '高度尺度 c', 1.0))),
    Preset('hyperbolic_paraboloid', '双曲抛物面', '抛物面', 'hyperbolic_paraboloid',
           'z = c(x²/a² − y²/b²)',
           '开口相反的抛物线截面沿 x 方向平移，形成马鞍面。',
           (_p('a', 'x 尺度 a', 1.5), _p('b', 'y 尺度 b', 1.2), _p('c', '高度尺度 c', 0.8))),
    Preset('elliptic_cylinder', '椭圆柱面', '柱面', 'elliptic_cylinder',
           'x²/a² + y²/b² = 1',
           '椭圆生成曲线沿 z 轴平移。',
           (_p('a', '半轴 a', 1.4), _p('b', '半轴 b', 1.0), _p('c', '半高 c', 1.8))),
    Preset('circular_cylinder', '圆柱面', '柱面', 'circular_cylinder',
           'x² + y² = r²',
           '圆生成曲线沿 z 轴平移。', (_p('a', '半径 r', 1.25), _p('c', '半高 c', 1.8))),
    Preset('hyperbolic_cylinder', '双曲柱面', '柱面', 'hyperbolic_cylinder',
           'x²/a² − y²/b² = 1',
           '双曲线生成曲线沿 z 轴平移。',
           (_p('a', '实半轴 a', 1.3), _p('b', '半轴 b', 1.0), _p('c', '半高 c', 1.8))),
    Preset('parabolic_cylinder', '抛物柱面', '柱面', 'parabolic_cylinder',
           'y² = 2px',
           '抛物线生成曲线沿 z 轴平移。', (_p('p', '焦准距 p', 1.0), _p('c', '半高 c', 1.8))),
    Preset('family_morph', '连续族形变', '连续族', 'family',
           'x²/a² + y²/b² − z²/c² = k',
           'k<0 为双叶，k=0 为锥，k>0 为单叶；双叶显式分为两支。',
           (_p('a', '半轴 a', 1.35), _p('b', '半轴 b', 1.05), _p('c', '半高 c', 1.25))),
)

PRESET_BY_KEY = {p.key: p for p in PRESETS}
FAMILIES = tuple(dict.fromkeys(p.family for p in PRESETS))
SURFACE_KEYS = tuple(p.key for p in PRESETS if p.key != 'family_morph')
