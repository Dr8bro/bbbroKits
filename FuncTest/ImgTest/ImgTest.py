"""ImgTest 核心：NumPy/SciPy 矩阵与图像算法测试。"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'ImgTestCore'))
import imgProviders

TOOL_INFO = {
    'desc': 'ImgTest 图像算法测试台：NumPy/SciPy 滤波、频域、几何与形态学算法',
    'features': ['NumPy 与 SciPy 图像算法静态注册，统一图片输入',
                 '共享 utils/resources/imgs 中全部图片，支持灰度与 RGB',
                 '按数据类型显示颜色、色标、矩阵标注与布局选项',
                 '异步计算、可逆动画、测试代码生成与 Manager 导出'],
    'requires': ['numpy', 'scipy', 'matplotlib', 'PIL'],
    'resource_dirs': ['imgs'],
}
PROVIDERS = imgProviders.PROVIDERS


def _self_test():
    import funcKit as fk
    ok = 0
    for provider in PROVIDERS:
        for key in (key for _, pairs in provider.catalog() for _, items in pairs
                    for key in items):
            spec = provider.spec(key)
            values = {name: param.default for name, param in spec.params.items()}
            plan = fk.compose_plan(list(spec.params), {}, values)
            frame = fk.compute_frame(spec, provider.resolve_fn(key), {}, plan,
                                     {}, {}, 0.0, show_inputs=False)
            assert frame['error'] is None, (provider.__name__, key, frame['error'])
            ok += 1
    print(f'IMGTEST_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
