"""gainDict — 增益纵模工作台的声明配置与界面文案。"""

TOOL_INFO = {
    'desc': '增益与纵模工作台：线型/饱和/纵模频率',
    'features': ['Lorentz/Gauss/矩形加宽线型', '饱和增益曲线', '纵模频率与增益曲线交点'],
}

WID = {'均匀加宽（Lorentz）': 'lorentz',
       '非均匀加宽（Gauss）': 'gauss', '矩形近似': 'rect'}
DEFAULTS = {'fre0': 300.0, 'deltFre': 0.1, 'dCavity': 0.1}

TEXT = {
    'title': 'GainGUI — 增益与纵模工作台',
    'file': '文件',
    'save': '保存参数',
    'load': '载入参数',
    'exit': '退出',
    'medium': ' 增益介质 ',
    'rows': (('fre0', '中心频率 / THz'), ('deltFre', '增益带宽 / THz'),
             ('dCavity', '腔长 / m')),
    'line_shape': '线型',
    'hole': '计入空间烧孔',
    'update': '更新',
    'gain_profile': 'Gain profile',
    'modes': 'Longitudinal modes',
    'saturated': 'With spatial hole burning (saturated)',
    'plot_title': 'Gain profile and longitudinal-mode distribution',
    'mode_count': '纵模数 {count}，模间隔 c/2L = {spacing:.3f} GHz',
    'peak_gain': '峰值增益 {gain:.4f}（线型归一化）',
    'sat_peak': '空间烧孔后峰值模增益 {gain:.4f}（饱和为原来的 {ratio:.1f}%）',
    'save_type': 'GainGUI 参数',
    'load_error': '载入失败',
}

__all__ = ['TOOL_INFO', 'WID', 'DEFAULTS', 'TEXT']
