"""TextTest 核心：静态注册文本测试 provider，不包含 SciPy 必缺依赖。"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'TextTestCore'))
import textProviders

TOOL_INFO = {
    'desc': 'TextTest 函数文本测试台：标准库/NumPy/架构测试的结构化文本结果',
    'features': ['静态注册 NumPy、Python 标准库与架构测试提供器',
                 '标量与文本完整显示，数组显示形状、类型、统计和前16项预览',
                 '固定值与组合用例、多输出勾选、异步执行与独立测试代码生成',
                 '不继承绘图视图，不创建 Matplotlib 画布或动画控件'],
    'requires': ['numpy'],
}
PROVIDERS = textProviders.PROVIDERS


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
    print(f'TEXTTEST_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
