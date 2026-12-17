"""electronCloudDict — 氢样电子云预设、默认值与界面文案。"""

TOOL_INFO = {
    'desc': '电子云绘制：氢样轨道波函数、三维概率采样、截面与径向分布',
    'features': ['原子序数 Z 缩放的氢样轨道与实轨道相位',
                 'SciPy 广义拉盖尔/缔合勒让德函数计算 |ψ|²',
                 '径向与角度逆 CDF 概率采样，固定种子可复现',
                 '逐批累积电子云、动态直方图与截面密度'],
    'requires': ['numpy', 'scipy'],
}

ORBITAL_PRESETS = (
    (1, 0, 0, '1s'), (2, 0, 0, '2s'), (2, 1, 0, '2pz'),
    (2, 1, 1, '2px'), (2, 1, -1, '2py'),
    (3, 2, 0, '3dz²'), (3, 2, 1, '3dxz'), (3, 2, -1, '3dyz'),
    (3, 2, 2, '3dxy'), (3, 2, -2, '3dx²−y²'),
    (4, 3, 0, '4fz³'), (4, 3, 1, '4fxz²'), (4, 3, -1, '4fyz²'),
    (4, 3, 2, '4fxyz'), (4, 3, -2, '4fz(x²−y²)'),
    (4, 3, 3, '4fx(x²−3y²)'), (4, 3, -3, '4fy(3x²−y²)'),
)
ORBITAL_BY_LABEL = {label: (n, l, m) for n, l, m, label in ORBITAL_PRESETS}
QUANTUM_RANGES = (('n', 1, 12), ('l', 0, 11), ('m', -11, 11), ('Z', 1, 30))

TEXT = {
    'title': 'electronCloud — 电子云绘制',
    'orbital': ' 轨道 ',
    'model': '物理模型',
    'model_help': ('模型为单电子氢样离子：ψ_nlm=R_nl(r)Y_l^m(θ,φ)，'
                   '原子序数 Z 使轨道尺度按 1/Z 缩小。能量 E_n=−13.6 Z²/n² eV。'
                   'm>0/m<0 分别显示 cos(mφ)/sin(|m|φ) 实轨道；颜色表示 ψ 相位，'
                   '点密度表示 |ψ|²。此模型不包含多电子屏蔽、电子关联或自旋。'),
    'sampling': ' 概率采样 ',
    'sample_rows': (('采样点数:', 'count', 12000, 10, 200000),
                    ('每帧新增:', 'increment', 80, 1, 2000),
                    ('随机种子:', 'seed', 7, 0, 2**32 - 1)),
    'resample': '重新采样',
    'last_frame': '显示末帧',
    'sampling_help': ('先由 P(r)=r²|R_nl|² 的逆 CDF 抽半径，再由 |Y_l^m|² '
                      '的极角边际分布抽 cosθ，最后均匀抽方位角 φ。因此样本不是'
                      '“均匀扔进球内”的拒绝采样。固定种子可复现全部点与动画帧。'),
    'sampling_help_title': '采样原理',
    'display': ' 显示 ',
    'images': '图像:',
    'display_options': (('3D 点云', 'cloud'), ('密度截面', 'section'),
                        ('径向概率', 'radial')),
    'section': '截面:',
    'planes': ('xy', 'xz', 'yz'),
    'default_plane': 'xz',
    'phase': '相位着色',
    'extent': '显示范围 ±a₀:',
    'auto': '留空自动',
    'display_help': ('显示范围留空时，按 n、l、Z 的径向概率 99.99% 分位数'
                     '自动选择，并覆盖当前样本包络；截面和三维点云使用该范围，径向图'
                     '显示完整计算网格。输入正数可手动覆盖，清空即可恢复自动。'
                     '相位着色不改变采样概率，蓝/橙分别代表 ψ 的正/负相位。'),
    'display_help_title': '显示选项',
    'info_title': ' 当前电子云 ',
    'plot_title': '{label}  显示范围 ±{extent:.6g} a₀（{mode}）',
    'busy': '正在后台计算轨道并采样…',
    'interrupted': '构建已中断',
    'interrupted_info': '构建已中断，可调整参数后重新采样。',
    'extent_modes': {'auto': '自动', 'manual': '手动'},
    'status': ('轨道：{label}    (n,l,m)=({n},{l},{m})    Z={z}\n'
               '能量：{energy:.6g} eV    帧：{frame}/{last_frame}\n'
               '累计点：{count} / {total}    显示点：{visible}\n'
               '显示范围：±{extent:.6g} a₀（{mode}）    '
               '径向网格：0~{radius:.6g} a₀\n'
               '平均半径：{mean:.5g} a₀    精确值：{exact:.5g} a₀\n'
               '偏差：{deviation:+.3g} a₀    均方根半径：{rms:.5g} a₀\n'
               '<z>：{mz:+.4g} a₀    <z²>：{mz2:.5g} a₀²'),
    'defaults': {'preset': '2pz', 'plane': 'xz', 'phase': True,
                 'show_cloud': True, 'show_section': True, 'show_radial': True},
    'errors': {
        'invalid_extent': '显示范围必须为空或正数',
        'parameter_title': '参数错误',
        'sample_number': '采样参数必须是有效数字',
        'increment_range': '每帧新增点数不能超过采样总点数',
        'extent_range': '显示范围必须为有限正数',
        'build': '电子云生成失败',
        'compute': '计算失败',
        'play': '播放失败',
    },
}


def validate_config():
    if len(ORBITAL_PRESETS) != 17 or len(ORBITAL_BY_LABEL) != 17:
        raise AssertionError('轨道预设必须唯一且完整')
    for n, l, m, _ in ORBITAL_PRESETS:
        if not 1 <= n <= 12 or not 0 <= l < n or not -l <= m <= l:
            raise AssertionError(f'非法轨道预设：{(n, l, m)}')


def _self_test():
    from scipy.integrate import quad
    from electronCloudCore import angular_wavefunction, radial_distribution
    import math
    import numpy as np
    validate_config()
    for n, l, m, _ in ORBITAL_PRESETS:
        radial_norm = quad(lambda r: radial_distribution(n, l, 1, r),
                           0, np.inf, epsabs=2e-10)[0]
        reference_phi = 0.0 if m >= 0 else math.pi / (2 * abs(m))
        angular_norm = quad(
            lambda u: (2 if m == 0 else 1) * math.pi *
            float(angular_wavefunction(l, m, math.acos(u), reference_phi) ** 2),
            -1, 1, epsabs=2e-10)[0]
        if not (math.isclose(radial_norm, 1, abs_tol=2e-8) and
                math.isclose(angular_norm, 1, abs_tol=2e-8)):
            raise AssertionError(f'{n},{l},{m} 波函数归一化失败')
    print(f'ELECTRONCLOUD_DICT_SELFTEST_OK {len(ORBITAL_PRESETS)}')
