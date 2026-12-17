"""LibTestDict — 动态库检查台的声明配置与界面文案。"""

TOOL_INFO = {
    'desc': 'LibTest 动态库检查台：按成员与签名快速测试未知库、未知类与未知函数',
    'features': ['dir() 扫描模块成员，inspect 读取签名与默认值',
                 '类别→库→子库→本模块成员多级选择，自动/手动下钻可控深度',
                 '读不到签名时改用 *args/**kwargs 字面量原始参数',
                 '类构造、类/静态方法、实例方法与属性统一测试',
                 '返回值对象进入上下文，可继续测试其可视化成员与调用链',
                 '未知参数按注解/默认值映射为标量、文本或字面量',
                 '未知库或 .py 文件即导即测，异步导入不阻塞界面',
                 '控制栏与参数表按内容自动显隐滚动条，参数说明悬停浮出不占界面',
                 '复用 PlotTest 的曲线/矩阵绘制、输出角色与代码生成'],
    'requires': ['numpy', 'matplotlib'],
}

CATEGORIES = (
    ('科学计算', ('math', 'cmath', 'statistics', 'random', 'decimal',
                  'fractions', 'numpy', 'numpy.linalg', 'numpy.fft',
                  'numpy.random', 'scipy', 'scipy.linalg', 'scipy.fft',
                  'scipy.special', 'scipy.stats', 'scipy.signal',
                  'scipy.ndimage')),
    ('文本与结构', ('string', 're', 'json', 'csv', 'datetime', 'collections',
                    'itertools', 'functools', 'operator', 'pathlib',
                    'textwrap', 'difflib')),
    ('图形与图像', ('matplotlib', 'matplotlib.pyplot', 'matplotlib.colors',
                    'matplotlib.cm', 'PIL', 'PIL.Image')),
    ('机器学习', ('sklearn', 'torch', 'torch.nn')),
)

ALL_LIBRARIES_LABEL = '所有库（当前环境检测到的所有库）'

MODULE_MEMBERS = '（本模块成员）'

TARGETS = tuple(dict.fromkeys(
    lib for _, libs in CATEGORIES for lib in libs))

DEFAULTS = {
    'target': 'math',
    'show_private': False,
    'show_attrs': False,
    'guess_arrays': False,
    'drill_mode': 'auto',
    'max_depth': 3,
}

TEXT = {
    'title': 'LibTest — 动态库检查台',
    'lib_box': ' 库层级 ',
    'level_category': '库类别',
    'level_library': '库名',
    'level_sub': '子库{index}',
    'member_box': ' 成员选择 ',
    'context_box': ' 返回值对象 ',
    'object': '对象',
    'object_group': '类别',
    'object_member': '成员',
    'context_all': '全部成员',
    'context_chain': '调用链',
    'context_empty': '（尚无可用返回值对象）',
    'target': '库名 / 文件',
    'import': '导入',
    'browse': '文件…',
    'private': '私有成员',
    'attrs': '非调用属性',
    'guess': '未注解参数按数组',
    'drill_mode': '下钻',
    'drill_auto': '自动',
    'drill_manual': '手动',
    'depth': '深度',
    'drill': '下钻',
    'drill_none': '当前项已无可下钻内容',
    'pick_library': '请选择库以载入成员',
    'pick_member': '请选择成员以生成参数',
    'lib_loading': '正在载入 {target} …',
    'lib_failed': '载入失败：{target}',
    'hint': '逐级选择库；自动模式按最大深度展开，手动模式按「下钻」按钮展开；'
            '「库名 / 文件」可输入模块名或 .py 路径后回车导入。',
    'loading': '正在导入 {target} …',
    'loaded': '已导入：{summary}',
    'failed': '导入失败',
    'empty': '目标中没有可测试的成员',
    'no_module': '尚未导入目标库',
    'file_types': (('Python 文件', '*.py'), ('所有文件', '*.*')),
    'save_code_type': 'Python 脚本',
    'code_title': '测试代码 — {name}.{key}',
}

__all__ = ['TOOL_INFO', 'CATEGORIES', 'ALL_LIBRARIES_LABEL', 'MODULE_MEMBERS',
           'TARGETS', 'DEFAULTS', 'TEXT']


def _self_test():
    assert DEFAULTS['target'] in TARGETS
    assert DEFAULTS['drill_mode'] in ('auto', 'manual')
    assert 2 <= DEFAULTS['max_depth'] <= 8
    assert MODULE_MEMBERS.startswith('（') and MODULE_MEMBERS.endswith('）')
    assert ALL_LIBRARIES_LABEL.startswith('所有库')
    names = [name for name, _ in CATEGORIES]
    assert len(names) == len(set(names))
    for name, libs in CATEGORIES:
        assert name and libs
    assert TEXT['member_box'] and TEXT['drill_none']
    print(f'LIBTEST_DICT_SELFTEST_OK {len(TARGETS)}')


if __name__ == '__main__':
    _self_test()
