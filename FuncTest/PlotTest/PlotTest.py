"""PlotTest 核心：静态注册绘图测试 provider，供普通 Manager 工具发现与导出。"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'PlotTestCore'))
import plotProviders

TOOL_INFO = {
    'desc': 'PlotTest 函数绘图测试台：NumPy/SciPy/标准库测试，曲线、热图与三维绘图',
    'features': ['脚本→主类→子类→函数四级选择，静态注册全部测试提供器',
                 '统一参数角色、输入对照、双自变量三维与多输出布局',
                 '按标量/曲线/矩阵/RGB/文本类型显隐对应显示选项',
                 '异步计算、可逆动画、测试代码生成与数组/标量输出'],
    'requires': ['numpy', 'scipy', 'matplotlib'],
}
PROVIDERS = plotProviders.PROVIDERS


def _self_test():
    import funcKit as fk
    ok = 0
    for provider in PROVIDERS:
        keys = [key for _, pairs in provider.catalog() for _, items in pairs
                for key in items]
        for key in keys:
            spec = provider.spec(key)
            values = {name: ((value.default,)
                             if isinstance(value.default, (list, tuple))
                             else value.default)
                      for name, value in spec.params.items()}
            plan = fk.compose_plan(list(spec.params), {}, values)
            frame = fk.compute_frame(spec, provider.resolve_fn(key), {}, plan,
                                     {}, {}, 0.0, show_inputs=False)
            assert frame['error'] is None, (provider.__name__, key, frame['error'])
            ok += 1
    print(f'PLOTTEST_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
