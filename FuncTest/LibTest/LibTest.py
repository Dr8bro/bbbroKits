"""LibTest 核心：动态导入未知库并生成函数/类成员测试 provider。"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'LibTestCore'))
import libInspector
import LibTestDict as cfg

TOOL_INFO = cfg.TOOL_INFO
DEFAULTS = cfg.DEFAULTS
TARGETS = cfg.TARGETS
CATEGORIES = cfg.CATEGORIES
ALL_LIBRARIES_LABEL = cfg.ALL_LIBRARIES_LABEL
MODULE_MEMBERS = cfg.MODULE_MEMBERS
list_submodules = libInspector.list_submodules
list_installed_libraries = libInspector.list_installed_libraries
module_available = libInspector.module_available


def make_provider(target=None, **options):
    """按配置导入目标库；target 省略时使用 Dict 默认库。"""
    merged = dict(DEFAULTS)
    merged.update(options)
    target = target or merged.pop('target')
    return libInspector.LibraryProvider().load_target(
        target,
        show_private=merged.get('show_private', False),
        show_attrs=merged.get('show_attrs', False),
        guess_arrays=merged.get('guess_arrays', False))


def _self_test():
    ok = libInspector._self_test()
    assert DEFAULTS['target'] in TARGETS
    print(f'LIBTEST_CORE_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
