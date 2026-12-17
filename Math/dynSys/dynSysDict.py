# -*- coding: utf-8 -*-
"""dynSysDict — 动力系统目录、工具声明与界面文案。

System/Parameter 模型、9 个系统注册表与 compute() 由 dynSysCore 提供；
本模块只构造界面文案、各模式默认计算设置和配置自检，不反向依赖 GUI。
自检：python dynSysDict.py → DYNSYS_DICT_SELFTEST_OK n
"""
from dynSysCore import (FAMILIES, MODES, SYSTEMS, SYSTEM_BY_KEY, Parameter,
                        System, compute, default_params, family_systems)

SYSTEM_BY_NAME = {system.name: system for system in SYSTEMS}


__all__ = [
    'TOOL_INFO', 'TEXT', 'MODES', 'Parameter', 'System', 'SYSTEMS',
    'SYSTEM_BY_KEY', 'SYSTEM_BY_NAME', 'FAMILIES', 'default_params',
    'family_systems', 'mode_labels', 'mode_key', 'settings_fields',
    'default_settings', 'validate_config',
]


TOOL_INFO = {
    'desc': '动力系统工具箱：9 个经典混沌与振动模型，动画/相图/庞加莱截面/分岔图',
    'features': ['单摆、受迫摆、双摆（混沌摆）与四类经典奇异吸引子/振子',
                 '逻辑斯蒂与海诺映射：分岔图、蛛网图、迭代序列',
                 'RK4 积分、双轨迹重正化最大李雅普诺夫指数',
                 '驱动周期频闪庞加莱截面与初值敏感性对数增长',
                 '摆与双摆摆动动画（关节、摆杆、末端拖尾）',
                 '能量守恒曲线、后台计算与统一生成入口'],
    'requires': ['numpy'],
}


HELP_TEXT = """左侧绘图，右侧按「系统族 → 系统」选择模型；填好模型参数与初始条件后点击「生成」。

绘图方式随系统不同：
- 摆动动画：单摆/受迫摆/双摆；摆杆与摆球逐帧运动，摆球拖尾显示历史轨迹。空格键暂停/继续。
- 时域曲线：状态变量随时间的演化。
- 相图 / 吸引子：连续系统画 (θ,ω) 等投影轨迹；离散映射画出迭代点集；洛伦兹/罗斯勒为三维相图。
- 庞加莱截面：每隔一个驱动周期 2π/Ω 取一个频闪点，舍弃前 20% 暂态。
- 分岔图：扫描逻辑斯蒂的 r 或海诺的 a，每个取值丢弃暂态后画出稳定迭代点。
- 李雅普诺夫指数：两条相距 ε 的轨道每 0.5 s（映射每步）重正化，曲线后半段均值 λ>0.05 判为混沌，|λ|≤0.05 视为临界或周期。
- 初值敏感性：初值加 ε 后两条轨迹距离 |δ(t)| 取对数坐标，指数增长段拟合增长率。
- 能量演化：无阻尼单摆/双摆的动能、势能与总能量；总能量相对漂移反映 RK4 精度。
- 蛛网图：逻辑斯蒂映射的 xₙ→xₙ₊₁ 折线在映射曲线与对角线之间往返。

计算设置：连续系统用积分时长与步长（RK4 定步长）；离散映射用迭代步数与暂态步数；
分岔图用扫描区间、扫描点数、暂态与保留点数。计算在后台线程执行，Tk 与
Matplotlib 更新只在 UI 线程进行；结果读数和完成状态显示在「计算状态」。
双摆相图可在「相图投影」中切换 θ₁–ω₁、θ₂–ω₂、θ₁–θ₂ 或末端轨迹 x–y。

默认参数均为数值验证过的代表工况：受迫摆 (b,A,Ω)=(0.22,2.7,1)、杜芬振子
(δ,α,β,γ,Ω)=(0.25,−1,1,0.3,1)、双摆由 120° 静止释放，均给出正的最大
李雅普诺夫指数，即混沌。"""


TEXT = {
    'title': 'dynSys — 动力系统工具箱',
    'window': HELP_TEXT,
    'help_title': '动力系统工具箱说明',
    'selection': ' 系统选择 ',
    'selection_hint': '按系统族选择经典模型',
    'select_labels': ('系统族', '系统'),
    'parameters': ' 模型参数 ',
    'initial': ' 初始条件 ',
    'mode': ' 绘图方式 ',
    'mode_label': '内容',
    'projection': '相图投影',
    'settings': ' 计算设置 ',
    'flow_fields': (('t_end', '积分时长 s'), ('dt', '积分步长 s')),
    'map_fields': (('n', '迭代步数'), ('transient', '暂态步数')),
    'sweep_fields': (('sweep_lo', '扫描起点'), ('sweep_hi', '扫描终点'),
                     ('sweep_count', '扫描点数'), ('transient', '暂态步数'),
                     ('keep', '保留点数')),
    'lyapunov_field': ('n', '迭代步数'),
    'cobweb_field': ('n', '迭代次数'),
    'frames_field': ('max_frames', '动画帧数'),
    'apply': '生成',
    'save': '保存图像',
    'restore': '恢复默认',
    'info_title': ' 计算状态 ',
    'empty': '选择系统与绘图方式，点击「生成」查看结果。',
    'busy': '计算中…',
    'status': '{name} · {mode}\n{lines}',
    'saved': '图像已保存：{path}',
    'saved_title': '保存图像',
    'play': '暂停',
    'pause': '播放',
    'speed_label': '速度(帧/秒):',
    'speed_default': 30,
    'speed_max': 60,
    'animation_hint': '空格暂停/继续',
    'modes': MODES,
    'defaults': {
        'max_frames': 720,
        'sweep_count': 1200,
        'sweep_transient': 300,
        'sweep_keep': 80,
        'map_n': 2000,
        'map_transient': 500,
        'map_trajectory_n': 200,
        'cobweb_n': 40,
    },
    'errors': {
        'title': '参数错误',
        'compute_title': '计算失败',
        'number': '{label} 不是合法数字',
        'finite': '{label} 必须是有限数值',
        'integer': '{label} 必须是整数',
        'save': '保存失败：{error}',
        'display': '绘图失败：{error}',
    },
}


def mode_labels(system):
    """系统支持的绘图方式中文标签（与 system.modes 同序）。"""
    return tuple(MODES[mode] for mode in system.modes)


def mode_key(system, label):
    """把界面标签换回模式键；未知标签给出明确错误。"""
    for mode in system.modes:
        if MODES[mode] == label:
            return mode
    raise ValueError(f'{system.name} 不支持绘图方式：{label}')


def settings_fields(system, mode):
    """当前系统与模式需要显示的计算设置字段 ((key, label), ...)。"""
    if system.kind == 'flow':
        fields = list(TEXT['flow_fields'])
        if mode == 'animation':
            fields.append(TEXT['frames_field'])
        return tuple(fields)
    if mode == 'bifurcation':
        return TEXT['sweep_fields']
    if mode in ('phase', 'trajectory'):
        return TEXT['map_fields']
    if mode == 'lyapunov':
        return (TEXT['lyapunov_field'],)
    if mode == 'cobweb':
        return (TEXT['cobweb_field'],)
    return ()


def default_settings(system, mode):
    """各模式计算设置的默认字符串（GUI 直接填入输入框）。"""
    d = TEXT['defaults']
    if system.kind == 'flow':
        out = {'t_end': f'{system.t_end:g}', 'dt': f'{system.dt:g}'}
        if mode == 'animation':
            out['max_frames'] = str(d['max_frames'])
        return out
    if mode == 'bifurcation':
        _key, lo, hi = system.sweep
        return {'sweep_lo': f'{lo:g}', 'sweep_hi': f'{hi:g}',
                'sweep_count': str(d['sweep_count']),
                'transient': str(d['sweep_transient']),
                'keep': str(d['sweep_keep'])}
    if mode == 'phase':
        return {'n': str(d['map_n']), 'transient': str(d['map_transient'])}
    if mode == 'lyapunov':
        return {'n': str(d['map_n'])}
    if mode == 'cobweb':
        return {'n': str(d['cobweb_n'])}
    return {'n': str(d['map_trajectory_n']), 'transient': '0'}


def validate_config():
    """检查系统注册表与界面文案/设置字段一一对应。"""
    if len(SYSTEMS) != 9 or len(SYSTEM_BY_KEY) != 9:
        raise AssertionError('必须注册 9 个唯一系统')
    if len(FAMILIES) != 4:
        raise AssertionError('系统族数量应为 4')
    for system in SYSTEMS:
        if not system.modes or not set(system.modes) <= set(MODES):
            raise AssertionError(f'{system.name} 的绘图方式未全部登记中文标签')
        if system.default_mode not in system.modes:
            raise AssertionError(f'{system.name} 默认模式不在支持列表内')
        if 'phase' in system.modes and not system.projections:
            raise AssertionError(f'{system.name} 缺少相图投影')
        labels = [label for label, _mapping in system.projections]
        if len(set(labels)) != len(labels):
            raise AssertionError(f'{system.name} 相图投影标签重复')
        for spec in system.params:
            if not spec.minimum <= spec.default <= spec.maximum:
                raise AssertionError(f'{system.name} 参数 {spec.key} 默认值越界')
            if spec.step <= 0:
                raise AssertionError(f'{system.name} 参数 {spec.key} 步长必须为正')
        for mode in system.modes:
            fields = settings_fields(system, mode)
            keys = [key for key, _label in fields]
            if len(set(keys)) != len(keys):
                raise AssertionError(f'{system.name}/{mode} 设置字段重复')
            defaults = default_settings(system, mode)
            if set(defaults) != set(keys):
                raise AssertionError(f'{system.name}/{mode} 默认设置与字段不一致')
    required_text = {'title', 'window', 'help_title', 'selection_hint',
                     'select_labels', 'apply', 'save', 'restore',
                     'info_title', 'empty', 'busy', 'status', 'errors',
                     'defaults', 'flow_fields', 'map_fields', 'sweep_fields'}
    if not required_text <= TEXT.keys():
        raise AssertionError('界面文案或默认设置缺失')


def _config_selftest():
    """验证目录/文案/默认设置，并对每个系统默认模式做一次轻量计算。"""
    validate_config()
    checks = []

    def check(ok, label):
        if not ok:
            raise AssertionError(label)
        checks.append(label)

    check(len(SYSTEMS) == 9 and len(SYSTEM_BY_KEY) == 9, '9 个唯一系统')
    check(len(FAMILIES) == 4, '4 个系统族')
    check(all(set(system.modes) <= set(MODES) for system in SYSTEMS),
          '所有绘图方式均有中文标签')
    check(all(system.default_mode in system.modes for system in SYSTEMS),
          '默认模式均在支持列表内')

    for system in SYSTEMS:
        labels = mode_labels(system)
        check(all(mode_key(system, label) == mode
                  for label, mode in zip(labels, system.modes)),
              f'{system.name} 模式标签往返一致')

    for system in SYSTEMS:
        for mode in system.modes:
            defaults = default_settings(system, mode)
            fields = settings_fields(system, mode)
            parsed = {}
            for key, value in defaults.items():
                parsed[key] = float(value)
            check(set(parsed) == {key for key, _label in fields},
                  f'{system.name}/{MODES[mode]} 设置字段齐全')

    lightweight = {
        'low': {'t_end': 2.0, 'dt': 0.02},
        'bifurcation': {'sweep_count': 50, 'transient': 30, 'keep': 10},
        'cobweb': {'n': 20},
    }
    for system in SYSTEMS:
        mode = system.default_mode
        settings = {key: float(value)
                    for key, value in default_settings(system, mode).items()}
        if system.kind == 'flow':
            settings.update(lightweight['low'])
            if mode == 'animation':
                settings['max_frames'] = 120
        elif mode == 'bifurcation':
            settings.update(lightweight['bifurcation'])
        elif mode == 'cobweb':
            settings.update(lightweight['cobweb'])
        else:
            settings['n'] = 300
            if 'transient' in settings:
                settings['transient'] = 60
        result = compute(system, default_params(system), system.ic, mode,
                         settings)
        check(result['kind'] in ('plot', 'animation'),
              f'{system.name} 默认模式 {MODES[mode]} 可计算')

    return len(checks)


def _self_test():
    count = _config_selftest()
    print(f'DYNSYS_DICT_SELFTEST_OK {count}')
    return count


if __name__ == '__main__':
    _self_test()
