"""manager — 统一管理工具核心（纯逻辑，无 GUI 依赖，配套同目录 managerGUI.py）。

涵盖：
- 工具发现 scan/refresh：从大小写不敏感的 GUI 后缀反推核心与 Readme；
  可选识别同目录 xxxDict.py / xxxDict/，不要求每个工具都有 Dict
- 自诉字典 read_info：AST 读取核心文件顶层 TOOL_INFO（不执行代码），
  提供 desc/features 等展示信息
- 依赖解析 deps：传递扫描顶层 import，按工具私有目录与公共 kits 解析归属
- 运行 spawn：subprocess 启动自测（捕获输出）或 GUI（独立进程），并登记到
  进程注册表 RUNNING
- 进程管理 running/kill/kill_all：列出存活子进程、强制关闭单个 / 全部
- 文档读取 readme_text / 默认程序打开 open_readme
- 代码统计 code_stats / code_stats_text / code_stats_markdown：文本框纯文本与
  Markdown 导出使用不同格式，全局统计给出总代码行数与总字节数
- 导出 export_single：单文件合并（核心/uiKit 源码包进闭包命名空间，
  注册到 sys.modules，视图 import 原样可用）
- 导出 export_bundle：文件夹捆绑（核心+uiKit+视图平铺，去除 sys.path 补丁）
- 资源导出：utils/resources/imgs（图片）与 utils/resources/texts（文本）共享目录，
  以及工具专属目录 / TOOL_INFO.resources 显式清单，自动归入文件夹导出的
  resources/<key>，并在单文件导出中 Base64 内嵌；视图统一经 resourceKit 定位
- 结构调整 restructure/restructure_all：所有普通工具统一平铺与嵌套互转
- 导出记录 record_export/load_exports/prune_exports：managerExports.py
  持久化导出路径，路径失效自动删除；reveal 打开资源管理器
- Readme 同步 sync_readme：关闭时按工具树格式重写 managerReadme 第一章
  （二级标题=子文件夹/已导出工具，简介来自 TOOL_INFO）

运行：python start.py（或 python utils/manager/managerGUI.py）；自测：python manager.py
"""
import ast
import base64
import importlib.util
import json
import os
import pathlib
import pprint
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time

_HERE = pathlib.Path(__file__).resolve().parent
ROOT = _HERE.parents[1]
UTILS_ROOT = ROOT / 'utils'
RESOURCES_ROOT = UTILS_ROOT / 'resources'
EMBEDDED_RESOURCE_MODULE = '_tk_atomic_resources'
_SELF = _HERE.stem


def read_info(path):
    """AST 读取核心顶层 TOOL_INFO 字典（不执行任何代码）。"""
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
    except (OSError, SyntaxError):
        return {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == 'TOOL_INFO'
                for t in node.targets):
            try:
                val = ast.literal_eval(node.value)
            except ValueError:
                return {}
            return val if isinstance(val, dict) else {}
    return {}


GUI_SUFFIXES = ('GUI', 'View', 'Ani', 'App', 'Window', 'Panel')


def _gui_suffix(filename):
    stem = pathlib.Path(filename).stem
    for suffix in GUI_SUFFIXES:
        if stem.lower().endswith(suffix.lower()) and len(stem) > len(suffix):
            return suffix
    return None


def _view_base(filename):
    stem = pathlib.Path(filename).stem
    suffix = _gui_suffix(filename)
    return stem[:-len(suffix)] if suffix else None


def _dict_for(d, base):
    target = (base + 'Dict').casefold()
    for path in sorted(d.iterdir()):
        if path.is_file() and path.suffix.lower() == '.py':
            if path.stem.casefold() == target:
                return path.name
        elif path.is_dir() and path.name.casefold() == target:
            return path.name
    return None


def _readme_for(d, base, core):
    candidates = [base + 'Readme.md', pathlib.Path(core).stem + 'Readme.md']
    for name in dict.fromkeys(candidates):
        if (d / name).exists():
            return name
    return None


def _aux_dirs(d, dirnames, sources):
    """显式路径归属优先，避免平铺同名辅助模块造成跨工具误认。"""
    result, inferred = [], []
    source_text = '\n'.join(sources)
    imports = set(re.findall(r'^\s*(?:from|import)\s+([A-Za-z_]\w*)',
                             source_text, re.MULTILINE))
    referenced_modules = set()
    for name in dirnames:
        child = d / name
        files = {p.name for p in child.iterdir() if p.is_file()}
        modules = {pathlib.Path(f).stem for f in files if f.endswith('.py')}
        if not modules or any(_view_base(f) for f in files):
            continue
        if re.search(rf"['\"]{re.escape(name)}['\"]", source_text):
            result.append(name)
            referenced_modules.update(modules)
        elif modules & imports:
            inferred.append((name, modules))
    result.extend(name for name, modules in inferred
                  if not modules & referenced_modules)
    return result


def _infer_core(d, pys, base, view):
    for target in (base + 'Core.py', base + '.py'):
        matches = [name for name in pys if name.casefold() == target.casefold()]
        if len(matches) == 1:
            return matches[0]
    try:
        tree = ast.parse((d / view).read_text(encoding='utf-8'))
    except (OSError, SyntaxError):
        return None
    imported = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported.extend(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module.split('.')[0])
    for name in imported:
        candidate = name + '.py'
        if candidate in pys and read_info(d / candidate):
            return candidate
    matches = [name for name in pys
               if name.lower() == base.lower() and read_info(d / name)]
    if len(matches) == 1:
        return matches[0]
    providers = [name for name in pys
                 if not _view_base(name) and read_info(d / name)]
    return providers[0] if len(providers) == 1 else None


def scan():
    """从可视化文件反推普通工具。"""
    tools = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames
                             if not d.startswith(('.', '_')) and d != 'utils')
        d = pathlib.Path(dirpath)
        pys = {f for f in filenames
               if f.endswith('.py') and not f.startswith('_')}
        views = [(f, _view_base(f)) for f in sorted(pys)]
        views = [(f, base) for f, base in views if base and base != _SELF]
        by_base = {}
        for view, base in views:
            by_base.setdefault(base, []).append(view)
        for base, candidates in by_base.items():
            view = min(candidates, key=lambda f: GUI_SUFFIXES.index(
                _gui_suffix(f)))
            core = _infer_core(d, pys, base, view)
            if core is None:
                continue
            dict_name = _dict_for(d, base)
            dict_path = d / dict_name if dict_name else None
            info_path = d / core
            if dict_path is not None:
                info_path = (dict_path / '__init__.py' if dict_path.is_dir()
                             else dict_path)
            info = read_info(info_path) or read_info(d / core)
            sources = [(d / core).read_text(encoding='utf-8'),
                       (d / view).read_text(encoding='utf-8')]
            if dict_path is not None and dict_path.is_file():
                sources.append(dict_path.read_text(encoding='utf-8'))
            aux_dirs = _aux_dirs(d, dirnames, sources)
            if dict_path is not None and dict_path.is_dir() and dict_name not in aux_dirs:
                aux_dirs.append(dict_name)
            rel = d.relative_to(ROOT).as_posix()
            tools.append(dict(
                name=base, dir=rel,
                group=rel.split('/')[0] if rel else '',
                core=core, view=view, dict=dict_name,
                readme=_readme_for(d, base, core),
                desc=info.get('desc', ''),
                features=list(info.get('features', [])),
                requires=list(info.get('requires', [])), info=info,
                aux_dirs=aux_dirs))
    return sorted(tools, key=lambda t: (t['group'], t['name']))


TOOLS = []
BY_NAME = {}

MANAGER_INFO = {
    'zh': '统一发现、运行、检查、导出和打包项目内的工具，并管理 Python 环境、主题与输出。',
    'en': 'Discovers, runs, tests, exports and packages project tools; manages Python environments, themes and output.',
}
GROUP_INFO = {
    'Algorithm': {
        'zh': '算法与迭代可视化：观察数值迭代、分形和搜索过程。',
        'en': 'Algorithms and iterative visualizations: numerical iteration, fractals and search processes.',
    },
    'FuncTest': {
        'zh': '函数测试工作台：用统一输入、参数角色和异步计算检查库函数。',
        'en': 'Function test benches with unified inputs, parameter roles and asynchronous computation.',
    },
    'Math': {
        'zh': '数学演示：曲线、空间几何、旋转、坐标变换与动力系统。',
        'en': 'Mathematical demonstrations: curves, spatial geometry, rotation, '
              'coordinate transforms and dynamical systems.',
    },
    'MediaLib': {
        'zh': '媒体处理：词云生成与 PDF 阅读、整理、导出工作台。',
        'en': 'Media processing: word-cloud generation and PDF reading, '
              'organizing and export workbenches.',
    },
    'Optics': {
        'zh': '光学演示：光谱、干涉与波动现象。',
        'en': 'Optical demonstrations: spectra, interference and wave phenomena.',
    },
    'Physics': {
        'zh': '物理仿真：运动、分布与量子系统演示。',
        'en': 'Physical simulations of motion, distributions and quantum systems.',
    },
    'Tools': {
        'zh': '通用工具：编解码、数据转换、通信与辅助功能。',
        'en': 'General utilities for codecs, data conversion, communication and support tasks.',
    },
    '': {
        'zh': '位于项目根目录的工具。',
        'en': 'Tools located at the project root.',
    },
}
# 本地可合并模块：全部核心 + 共享视图模块（refresh 时重建）
LOCAL = {}


def tool_dir(t):
    return ROOT / t['dir']


def tool_path(t, key):
    return tool_dir(t) / t[key]


def refresh():
    """重新扫描文件夹，重建 TOOLS/BY_NAME/LOCAL（含辅助脚本目录）。"""
    global TOOLS, BY_NAME
    TOOLS = scan()
    BY_NAME = {t['name']: t for t in TOOLS}
    LOCAL.clear()
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if not d.startswith(('.', '_'))]
        for filename in filenames:
            path = pathlib.Path(dirpath) / filename
            if path.suffix == '.py' and not filename.startswith('_'):
                LOCAL.setdefault(path.stem, path)
    for t in TOOLS:
        core = tool_path(t, 'core')
        LOCAL[t['name']] = core
        LOCAL[core.stem] = core
        if t.get('dict'):
            dict_path = tool_path(t, 'dict')
            if dict_path.is_file():
                LOCAL[dict_path.stem] = dict_path
            elif dict_path.is_dir():
                init = dict_path / '__init__.py'
                if init.is_file():
                    LOCAL[dict_path.name] = init
    return TOOLS


refresh()

_SYS_PATH_RE = re.compile(
    r"sys\.path\.insert\(\s*0,\s*str\(pathlib\.Path\(__file__\)\.resolve\(\)"
    r"((?:\.parent)+)"
    r"((?:\s*/\s*'utils')?\s*/\s*'kits')?\)\)\s*\n")
_GROUP_PATH_RE = re.compile(
    r"sys\.path\.insert\(0, str\(pathlib\.Path\(__file__\)\.resolve\(\)"
    r"\.parents\[1\]\)\)\s*\n")
_AUX_PATH_RE = re.compile(
    r"sys\.path\.insert\(\s*0,\s*str\(pathlib\.Path\(__file__\)\.resolve\(\)"
    r"((?:\.parent)+)\s*/\s*'([^']+)'\)\)\s*\n")


def _with_depth(src, depth):
    """把视图的 sys.path 补丁改写为指定 .parent 深度（到根目录）。"""
    def repl(m):
        tail = " / 'utils' / 'kits'" if m.group(2) else ''
        return ('sys.path.insert(0, str(pathlib.Path(__file__).resolve()'
                + '.parent' * depth + tail + '))\n')
    return _SYS_PATH_RE.sub(repl, src)


def _with_aux_depth(src, depth, renames=None):
    renames = renames or {}

    def repl(m):
        name = renames.get(m.group(2), m.group(2))
        return ('sys.path.insert(0, str(pathlib.Path(__file__).resolve()'
                + '.parent' * depth + f' / {name!r}))\n')
    return _AUX_PATH_RE.sub(repl, src)


def _write_source(path, text):
    """改写路径时保留原文件换行符，确保结构往返不产生内容漂移。"""
    newline = '\r\n' if b'\r\n' in path.read_bytes() else '\n'
    with path.open('w', encoding='utf-8', newline=newline) as stream:
        stream.write(text)


_MAIN_GUARD = re.compile(
    r'\nif __name__ == [\'"]__main__[\'"]:\n    _self_test\(\)\s*\Z')


def _imports_of(src):
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    names = []

    def collect(statements):
        for node in statements:
            if isinstance(node, ast.Import):
                names.extend(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module.split('.')[0])
            elif isinstance(node, ast.Try):
                for body in (node.body, node.orelse, node.finalbody):
                    collect(body)
                for handler in node.handlers:
                    collect(handler.body)

    collect(tree.body)
    return names


def _tool_modules(t):
    """本地模块按工具根目录、辅助目录、全局顺序归属，同名模块互不串用。"""
    paths = {}
    for name in reversed(t.get('aux_dirs', [])):
        for path in sorted((tool_dir(t) / name).rglob('*.py')):
            if not path.name.startswith('_'):
                paths[path.stem] = path
    dict_name = t.get('dict')
    if dict_name and (tool_dir(t) / dict_name).is_dir():
        directory = tool_dir(t) / dict_name
        init = directory / '__init__.py'
        if init.is_file():
            paths[directory.name] = init
        for path in sorted(directory.rglob('*.py')):
            if not path.name.startswith('_'):
                paths[path.stem] = path
    for path in sorted(tool_dir(t).glob('*.py')):
        if not path.name.startswith('_'):
            paths[path.stem] = path
    paths[t['name']] = tool_path(t, 'core')
    for name, path in LOCAL.items():
        paths.setdefault(name, path)
    return paths


def _dependency_paths(t):
    """返回工具依赖名到实际文件的映射，而非全局同名模块。"""
    paths = _tool_modules(t)
    seen = {}
    stack = [name for name in _imports_of(tool_path(t, 'view').read_text(
                 encoding='utf-8')) if name in paths]
    while stack:
        name = stack.pop()
        path = paths[name]
        if name in seen:
            continue
        seen[name] = path
        stack.extend(dep for dep in _imports_of(
            path.read_text(encoding='utf-8')) if dep in paths)
    return seen


def deps(t):
    """视图运行所需的本地模块名集合（不含视图自身，含传递依赖）。"""
    return sorted(_dependency_paths(t))


def _ordered_dependency_paths(t):
    paths = _dependency_paths(t)
    ordered, visiting = [], set()

    def visit(name):
        if name in ordered or name in visiting:
            return
        visiting.add(name)
        for dep in _imports_of(paths[name].read_text(encoding='utf-8')):
            if dep in paths:
                visit(dep)
        visiting.remove(name)
        ordered.append(name)

    main = tool_path(t, 'core').stem
    for name in sorted(set(paths) - {main}):
        visit(name)
    if main in paths:
        visit(main)
    return [(name, paths[name]) for name in ordered]


def _ordered_deps(t):
    return [name for name, _ in _ordered_dependency_paths(t)]


def _python_in_prefix(prefix):
    prefix = pathlib.Path(prefix)
    candidates = (prefix / 'Scripts' / 'python.exe',
                  prefix / 'python.exe', prefix / 'bin' / 'python')
    return next((p for p in candidates if p.is_file()), None)


def _run_json(argv):
    try:
        p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           text=True, encoding='utf-8', errors='replace', timeout=10,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return None


def _conda_env_prefixes(home=None):
    """不启动 conda：从 environments.txt 与已知 envs/ 目录收集环境前缀。"""
    home = pathlib.Path(home) if home is not None else pathlib.Path.home()
    prefixes, keys = [], set()

    def add(prefix):
        prefix = pathlib.Path(prefix)
        try:
            key = str(prefix.resolve()).casefold()
        except OSError:
            key = str(prefix.absolute()).casefold()
        if key not in keys and prefix.is_dir():
            keys.add(key)
            prefixes.append(prefix)

    try:
        text = (home / '.conda' / 'environments.txt').read_text(encoding='utf-8')
    except OSError:
        text = ''
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith('#'):
            add(line)

    roots = [home / '.conda']
    for prefix in (sys.prefix, os.environ.get('CONDA_PREFIX', '')):
        if prefix:
            prefix = pathlib.Path(prefix)
            roots.append(prefix.parent.parent
                         if prefix.parent.name.casefold() == 'envs'
                         else prefix)
    conda = shutil.which('conda')
    if conda:
        roots.extend(pathlib.Path(conda).resolve().parents)
    seen = set()
    for root in roots:
        key = str(root).casefold()
        if key in seen:
            continue
        seen.add(key)
        envs = root / 'envs'
        if envs.is_dir():
            for child in sorted(envs.iterdir()):
                if child.is_dir():
                    add(child)
    return prefixes


def discover_environments():
    """发现可运行的 Python 环境，当前解释器始终排在首位。

    默认不启动 conda 子进程：直接读取 environments.txt 与 envs/ 目录；
    一个 conda 环境都没找到时才回退到 `conda env list --json`。
    """
    found = []

    def add(path, name, kind):
        if not path:
            return
        path = pathlib.Path(path)
        if 'windowsapps' in str(path).casefold():
            return
        try:
            key = str(path.resolve()).casefold()
        except OSError:
            key = str(path.absolute()).casefold()
        if not path.is_file() or any(e['key'] == key for e in found):
            return
        found.append({'key': key, 'name': name, 'path': str(path),
                      'kind': kind})

    current_name = os.environ.get('CONDA_DEFAULT_NAME') or pathlib.Path(
        sys.prefix).name or 'Python'
    add(sys.executable, current_name, 'current')
    virtual_env = os.environ.get('VIRTUAL_ENV')
    add(_python_in_prefix(virtual_env) if virtual_env else None,
        pathlib.Path(virtual_env).name if virtual_env else '', 'venv')
    for prefix in os.environ.get('CONDA_PREFIX', '').split(os.pathsep):
        add(_python_in_prefix(prefix), pathlib.Path(prefix).name, 'conda')
    for prefix in _conda_env_prefixes():
        add(_python_in_prefix(prefix), prefix.name, 'conda')

    conda = shutil.which('conda')
    if conda and not any(e['kind'] == 'conda' for e in found):
        data = _run_json([conda, 'env', 'list', '--json'])
        for prefix in (data or {}).get('envs', []):
            add(_python_in_prefix(prefix), pathlib.Path(prefix).name, 'conda')
    launcher = shutil.which('py')
    if launcher:
        try:
            p = subprocess.run([launcher, '-0p'], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True,
                               encoding='utf-8', errors='replace', timeout=10,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            for line in p.stdout.splitlines():
                match = re.search(r'^\s*-V:([^\s]+)\s+(\S.*)$', line)
                if match:
                    add(match.group(2).strip(), f'Python {match.group(1)}', 'launcher')
        except (OSError, subprocess.SubprocessError):
            pass
    path_python = shutil.which('python')
    add(path_python, pathlib.Path(path_python).parent.name if path_python else '',
        'path')
    for entry in found:
        entry['current'] = entry['kind'] == 'current'
    return found


def _same_executable(executable):
    if not executable:
        return True
    try:
        return pathlib.Path(executable).resolve() == pathlib.Path(
            sys.executable).resolve()
    except OSError:
        return pathlib.Path(executable).absolute() == pathlib.Path(
            sys.executable).absolute()


def check_env(t, executable=None):
    """检测所选解释器缺失的第三方模块；外部环境通过一次性子进程查询。"""
    required = list(t.get('requires') or [])
    if not required:
        return []
    if _same_executable(executable):
        missing = []
        for module in required:
            try:
                if importlib.util.find_spec(module) is None:
                    missing.append(module)
            except (ImportError, ValueError):
                missing.append(module)
        return missing
    code = ('import importlib.util,json,sys;'
            'print(json.dumps([m for m in sys.argv[2:] '
            'if importlib.util.find_spec(m) is None]))')
    try:
        p = subprocess.run([executable, '-c', code, 'check_env', *required],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           text=True, encoding='utf-8', errors='replace', timeout=15,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return required
    if p.returncode != 0:
        return required
    try:
        missing = json.loads(p.stdout)
    except json.JSONDecodeError:
        return required
    return missing if isinstance(missing, list) else required


# ---------------- 进程注册表 ----------------
RUNNING = []


def _prune():
    RUNNING[:] = [e for e in RUNNING if e['popen'].poll() is None]


def track(popen, name, kind):
    """登记一个已启动的子进程，供 running/kill/kill_all 管理。"""
    _prune()
    RUNNING.append({'name': name, 'kind': kind, 'popen': popen})
    return popen


def running():
    """存活子进程列表（自动清理已退出者）。"""
    _prune()
    return list(RUNNING)


def kill(entry):
    """强制关闭单个子进程（Windows TerminateProcess）。返回 pid。"""
    entry['popen'].terminate()
    return entry['popen'].pid


def kill_all():
    """强制关闭全部存活子进程。返回关闭数量。"""
    live = running()
    for e in live:
        e['popen'].terminate()
    return len(live)


def spawn(t, kind, executable=None):
    """启动子进程。kind='test' 捕获输出（无控制台）；'gui' 独立进程。"""
    python = executable or sys.executable
    fname = t['core'] if kind == 'test' else t['view']
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
               PYTHONUNBUFFERED='1')
    pp = env.get('PYTHONPATH')
    # 嵌套布局下跨工具依赖（如 rateEq→gain）不在视图目录，须把依赖模块所在
    # 目录一并加入 PYTHONPATH；平铺导出 bundle 中依赖已同目录，此项无副作用。
    paths = [str(ROOT)] + [str(path.parent) for path in
                           _dependency_paths(t).values()]
    env['PYTHONPATH'] = os.pathsep.join(dict.fromkeys(paths)) + (
        os.pathsep + pp if pp else '')
    if kind == 'test':
        p = subprocess.Popen(
            [python, '-X', 'utf8', fname], cwd=str(tool_dir(t)),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='replace', env=env,
            creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        argv = [python, '-X', 'utf8', fname]
        p = subprocess.Popen(
            argv, cwd=str(tool_dir(t)), env=env,
            creationflags=subprocess.DETACHED_PROCESS)
    return track(p, t['name'], kind)


def readme_text(t):
    if not t['readme']:
        return f'（{t["name"]} 暂无 Readme 文档）'
    return tool_path(t, 'readme').read_text(encoding='utf-8')


def open_readme(t):
    if not t['readme']:
        raise FileNotFoundError(f'{t["name"]} 暂无 Readme 文档')
    path = tool_path(t, 'readme')
    if os.name == 'nt':
        os.startfile(str(path))
    else:
        subprocess.Popen(['xdg-open', str(path)])
    return path


def code_stats(t):
    files = []
    paths = [path for _, path in _ordered_dependency_paths(t)]
    paths.append(tool_path(t, 'view'))
    seen = set()
    for path in paths:
        path = pathlib.Path(path)
        if path in seen:
            continue
        seen.add(path)
        raw = path.read_bytes()
        text = raw.decode('utf-8')
        lines = text.splitlines()
        blank = sum(not line.strip() for line in lines)
        comment = sum(line.lstrip().startswith('#') for line in lines
                      if line.strip())
        try:
            label = path.relative_to(ROOT).as_posix()
        except ValueError:
            label = str(path)
        files.append(dict(path=label, total=len(lines),
                          code=len(lines) - blank - comment,
                          comment=comment, blank=blank,
                          bytes=len(raw)))
    totals = {key: sum(row[key] for row in files)
              for key in ('total', 'code', 'comment', 'blank', 'bytes')}
    return dict(name=t['name'], files=files, total=totals)


def _plain_stats_table(rows, total, labels):
    width = max([len(labels['path'])] + [len(row['path']) for row in rows])
    header = (f"{labels['path']:<{width}}  {labels['total']:>8}  "
              f"{labels['code']:>8}  {labels['comment']:>8}  "
              f"{labels['blank']:>8}  {labels['bytes']:>12}")
    lines = [header, '-' * len(header)]
    for row in rows + [dict(path=labels['sum'], **total)]:
        lines.append(f"{row['path']:<{width}}  {row['total']:>8}  "
                     f"{row['code']:>8}  {row['comment']:>8}  "
                     f"{row['blank']:>8}  {row['bytes']:>12}")
    return lines


def code_stats_text(t, language='zh'):
    stats = code_stats(t)
    en = language == 'en'
    labels = {
        'title': 'Code statistics' if en else '代码统计',
        'tool': 'Tool' if en else '工具',
        'scope': ('Core, view, and local dependency modules.'
                  if en else '统计范围：核心、视图及本地依赖模块。'),
        'path': 'File' if en else '文件',
        'total': 'Total lines' if en else '总行数',
        'code': 'Code lines' if en else '代码行',
        'comment': 'Comment lines' if en else '注释行',
        'blank': 'Blank lines' if en else '空行',
        'bytes': 'Bytes' if en else '字节',
        'sum': 'Total' if en else '合计',
        'note': ('Code lines exclude blank lines and whole-line # comments; '
                 'docstrings count as code.' if en else
                 '代码行不含空行与整行 # 注释；文档字符串计入代码行。'),
    }
    separator = ': ' if en else '：'
    total = stats['total']
    parts = [f"{labels['title']} — {stats['name']}",
             f"{labels['tool']}{separator}{stats['name']}",
             f"{labels['total']}{separator}{total['total']}",
             f"{labels['code']}{separator}{total['code']}",
             f"{labels['bytes']}{separator}{total['bytes']}", '',
             labels['scope'], '']
    parts.extend(_plain_stats_table(stats['files'], total, labels))
    parts.extend(['', labels['note'], ''])
    return '\n'.join(parts)


def code_stats_markdown(t, language='zh'):
    stats = code_stats(t)
    en = language == 'en'
    labels = {
        'title': 'Code statistics' if en else '代码统计',
        'tool': 'Tool' if en else '工具',
        'scope': ('Core, view, and local dependency modules.'
                  if en else '统计范围：核心、视图及本地依赖模块。'),
        'path': 'File' if en else '文件',
        'total': 'Total lines' if en else '总行数',
        'code': 'Code lines' if en else '代码行',
        'comment': 'Comment lines' if en else '注释行',
        'blank': 'Blank lines' if en else '空行',
        'bytes': 'Bytes' if en else '字节',
        'sum': 'Total' if en else '合计',
        'note': ('Code lines exclude blank lines and whole-line # comments; '
                 'docstrings count as code.' if en else
                 '代码行不含空行与整行 # 注释；文档字符串计入代码行。'),
    }
    separator = ': ' if en else '：'
    parts = [f'# {labels["title"]} — {stats["name"]}', '',
             f'- {labels["tool"]}{separator}`{stats["name"]}`',
             f'- {labels["scope"]}', '',
             f'| {labels["path"]} | {labels["total"]} | {labels["code"]} '
             f'| {labels["comment"]} | {labels["blank"]} | {labels["bytes"]} |',
             '|---|---:|---:|---:|---:|---:|']
    for row in stats['files']:
        parts.append(f'| `{row["path"]}` | {row["total"]} | {row["code"]} '
                     f'| {row["comment"]} | {row["blank"]} | {row["bytes"]} |')
    total = stats['total']
    parts.append(f'| **{labels["sum"]}** | {total["total"]} | {total["code"]} '
                 f'| {total["comment"]} | {total["blank"]} | {total["bytes"]} |')
    parts.extend(['', labels['note'], ''])
    return '\n'.join(parts)


def export_code_stats(t, dest, language='zh'):
    report = code_stats_markdown(t, language)
    dest = pathlib.Path(dest)
    dest.write_text(report, encoding='utf-8')
    return dest, report


def all_code_stats(tools=None):
    tools = list(TOOLS if tools is None else tools)
    rows = [code_stats(t) for t in tools]
    files = {}
    shared = {}
    for row in rows:
        for item in row['files']:
            files[item['path']] = item
            shared[item['path']] = shared.get(item['path'], 0) + 1
    totals = {key: sum(item[key] for item in files.values())
              for key in ('total', 'code', 'comment', 'blank', 'bytes')}
    return dict(tools=[dict(name=row['name'], files=len(row['files']),
                            total=row['total']) for row in rows],
                files=[files[path] for path in sorted(files)],
                shared=[path for path, count in shared.items() if count > 1],
                total=totals)


def all_code_stats_text(tools=None, language='zh'):
    stats = all_code_stats(tools)
    en = language == 'en'
    labels = {
        'title': 'Code statistics' if en else '代码统计',
        'scope': ('Unique core, view, and dependency files across all tools; '
                  'shared modules are counted once.' if en else
                  '统计全部工具的核心、视图与依赖文件；共享模块只计一次。'),
        'tool': 'Tool' if en else '工具', 'count': 'Tools' if en else '工具数',
        'files': 'Files' if en else '文件数',
        'path': 'File' if en else '文件', 'total': 'Total lines' if en else '总行数',
        'code': 'Code lines' if en else '代码行',
        'comment': 'Comment lines' if en else '注释行',
        'blank': 'Blank lines' if en else '空行', 'bytes': 'Bytes' if en else '字节',
        'sum': 'Total' if en else '合计',
        'shared': 'Shared files' if en else '共享文件',
        'note': ('Code lines exclude blank lines and whole-line # comments; '
                 'docstrings count as code.' if en else
                 '代码行不含空行与整行 # 注释；文档字符串计入代码行。'),
    }
    separator = ': ' if en else '：'
    total = stats['total']
    parts = [labels['title'],
             f"{labels['count']}{separator}{len(stats['tools'])}",
             f"{labels['files']}{separator}{len(stats['files'])}",
             f"{labels['total']}{separator}{total['total']}",
             f"{labels['code']}{separator}{total['code']}",
             f"{labels['bytes']}{separator}{total['bytes']}",
             f"{labels['shared']}{separator}{len(stats['shared'])}", '',
             labels['scope'], '', labels['tool']]
    tool_width = max([len(labels['tool'])] +
                     [len(row['name']) for row in stats['tools']])
    header = (f"{labels['tool']:<{tool_width}}  {labels['files']:>8}  "
              f"{labels['total']:>10}  {labels['code']:>10}  "
              f"{labels['comment']:>10}  {labels['blank']:>10}  "
              f"{labels['bytes']:>14}")
    parts.extend([header, '-' * len(header)])
    for row in stats['tools']:
        item = row['total']
        parts.append(f"{row['name']:<{tool_width}}  {row['files']:>8}  "
                     f"{item['total']:>10}  {item['code']:>10}  "
                     f"{item['comment']:>10}  {item['blank']:>10}  "
                     f"{item['bytes']:>14}")
    parts.extend(['', labels['path']])
    parts.extend(_plain_stats_table(stats['files'], total, labels))
    parts.extend(['', labels['note'], ''])
    return '\n'.join(parts)


def all_code_stats_markdown(tools=None, language='zh'):
    stats = all_code_stats(tools)
    en = language == 'en'
    labels = {
        'title': 'Code statistics' if en else '代码统计',
        'scope': ('Unique core, view, and dependency files across all tools; '
                  'shared modules are counted once.' if en else
                  '统计全部工具的核心、视图与依赖文件；共享模块只计一次。'),
        'tool': 'Tool' if en else '工具', 'count': 'Tools' if en else '工具数',
        'files': 'Files' if en else '文件数',
        'path': 'File' if en else '文件', 'total': 'Total lines' if en else '总行数',
        'code': 'Code lines' if en else '代码行',
        'comment': 'Comment lines' if en else '注释行',
        'blank': 'Blank lines' if en else '空行', 'bytes': 'Bytes' if en else '字节',
        'sum': 'Total' if en else '合计',
        'shared': 'Shared files' if en else '共享文件',
        'note': ('Code lines exclude blank lines and whole-line # comments; '
                 'docstrings count as code.' if en else
                 '代码行不含空行与整行 # 注释；文档字符串计入代码行。'),
    }
    separator = ': ' if en else '：'
    total = stats['total']
    parts = [f'# {labels["title"]}', '', f'- {labels["scope"]}',
             f'- {labels["count"]}{separator}{len(stats["tools"])}',
             f'- {labels["files"]}{separator}{len(stats["files"])}',
             f'- {labels["total"]}{separator}{total["total"]}',
             f'- {labels["code"]}{separator}{total["code"]}',
             f'- {labels["bytes"]}{separator}{total["bytes"]}',
             f'- {labels["shared"]}{separator}{len(stats["shared"])}', '',
             f'| {labels["tool"]} | {labels["files"]} | {labels["total"]} '
             f'| {labels["code"]} | {labels["comment"]} | {labels["blank"]} '
             f'| {labels["bytes"]} |', '|---|---:|---:|---:|---:|---:|---:|']
    for row in stats['tools']:
        total = row['total']
        parts.append(f'| `{row["name"]}` | {row["files"]} | {total["total"]} '
                     f'| {total["code"]} | {total["comment"]} | {total["blank"]} '
                     f'| {total["bytes"]} |')
    parts.extend(['', f'## {labels["path"]}', '',
                  f'| {labels["path"]} | {labels["total"]} | {labels["code"]} '
                  f'| {labels["comment"]} | {labels["blank"]} | {labels["bytes"]} |',
                  '|---|---:|---:|---:|---:|---:|'])
    for row in stats['files']:
        parts.append(f'| `{row["path"]}` | {row["total"]} | {row["code"]} '
                     f'| {row["comment"]} | {row["blank"]} | {row["bytes"]} |')
    total = stats['total']
    parts.append(f'| **{labels["sum"]}** | {total["total"]} | {total["code"]} '
                 f'| {total["comment"]} | {total["blank"]} | {total["bytes"]} |')
    parts.extend(['', labels['note'], ''])
    return '\n'.join(parts)


def export_all_code_stats(dest, language='zh', tools=None):
    report = all_code_stats_markdown(tools, language)
    dest = pathlib.Path(dest)
    dest.write_text(report, encoding='utf-8')
    return dest, report


def _strip_view_patches(src):
    """去掉子目录视图的 sys.path 补丁（任意深度）与随之失效的 import。"""
    src = _SYS_PATH_RE.sub('', src)
    src = _GROUP_PATH_RE.sub('', src)
    src = _AUX_PATH_RE.sub('', src)
    if not re.search(r'\bpathlib\b', src.replace('import pathlib\n', '')):
        src = src.replace('import pathlib\n', '')
    return src


def _export_module_src(name, path=None):
    src = pathlib.Path(path or LOCAL[name]).read_text(encoding='utf-8')
    return _strip_view_patches(src)


def _export_view_src(t):
    return _strip_view_patches(tool_path(t, 'view').read_text(encoding='utf-8'))


def resource_dir(t):
    """工具资源目录约定：utils/resources/<tool>/。"""
    return RESOURCES_ROOT / t['name']


def resource_files(t):
    """返回工具专属资源目录下全部文件，相对路径按 POSIX 分隔符排序。"""
    d = resource_dir(t)
    if not d.is_dir():
        return []
    return [(p.relative_to(d).as_posix(), p) for p in sorted(d.rglob('*'))
            if p.is_file()]


def resource_entries(t):
    """返回 (资源键, 源路径)：工具专属目录、共享资源目录与显式资源清单。

    共享资源目录由 TOOL_INFO.resource_dirs 声明（如 imgs 整体导出），显式资源由
    TOOL_INFO.resources 逐文件声明（如 'imgs/earth.png'、'texts/maoSelectedWorksVol1.txt'）。
    """
    info = t.get('info', {})
    entries = {}
    for name in [t['name'], *info.get('resource_dirs', [])]:
        directory = RESOURCES_ROOT / name
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob('*')):
            if path.is_file():
                key = f'{name}/{path.relative_to(directory).as_posix()}'
                entries[key] = path
    for item in info.get('resources', []):
        rel = pathlib.PurePosixPath(str(item).replace('\\', '/'))
        if rel.is_absolute() or '..' in rel.parts or not rel.parts:
            raise ValueError(f'无效的资源路径: {item}')
        path = RESOURCES_ROOT.joinpath(*rel.parts)
        if not path.is_file():
            raise FileNotFoundError(f'资源文件不存在: {rel.as_posix()}')
        entries[rel.as_posix()] = path
    return sorted(entries.items())


def _resource_payload(t):
    return {key: base64.b64encode(path.read_bytes()).decode('ascii')
            for key, path in resource_entries(t)}


def _embedded_resource_code(t):
    """生成单文件导出使用的 Base64 资源模块注册代码。"""
    payload = _resource_payload(t)
    if not payload:
        return ''
    module = EMBEDDED_RESOURCE_MODULE
    return ('\n# ---------------- 内嵌资源 ----------------\n'
            f'{module} = _types.ModuleType({module!r})\n'
            f'{module}.RESOURCES = {pprint.pformat(payload, width=88)}\n'
            f'_sys.modules[{module!r}] = {module}\n\n')


def export_single(t, dest):
    """单文件导出：核心/uiKit 包进闭包命名空间并注册 sys.modules。

    核心函数引用其模块常量时经闭包单元解析，彼此隔离不串名；
    视图的 import/from-import 原样保留，直接命中已注册模块。工具资源按工具目录、
    TOOL_INFO.resource_dirs 共享目录与 TOOL_INFO.resources 显式清单自动 Base64
    内嵌，运行期由 resourceKit 还原。
    """
    dest = pathlib.Path(dest)
    mods = _ordered_dependency_paths(t)
    mod_names = [name for name, _ in mods]
    parts = [f'"""{t["view"][:-3]} — 独立运行版（manager 自动导出）。\n\n'
             f'合并模块：{", ".join(mod_names)}。视图代码原样附后。\n'
             f'运行：python {dest.name}\n"""\n'
             'import sys as _sys\n'
             'import types as _types\n\n']
    for name, path in mods:
        src = _export_module_src(name, path)
        src = _MAIN_GUARD.sub('\n', src)
        parts.append(f'def _ns_{name}():\n'
                     f'    __name__ = {name!r}\n'
                     f'{textwrap.indent(src, "    ")}\n'
                     '    return dict(locals())\n\n')
    parts.append('def _register(_name, _ns):\n'
                 '    _m = _types.ModuleType(_name)\n'
                 '    _m.__dict__.update(_ns)\n'
                 '    _sys.modules[_name] = _m\n'
                 '    return _m\n\n')
    for name, _ in mods:
        parts.append(f'{name} = _register({name!r}, _ns_{name}())\n')
    parts.append(_embedded_resource_code(t))
    view_src = _export_view_src(t)
    parts.append('\n\n# ---------------- 视图代码 ----------------\n'
                 + view_src)
    dest.write_text(''.join(parts), encoding='utf-8')
    return dest


def _replace_path(src, dst, attempts=10):
    """Windows 下目录改名可能被杀毒扫描/索引器短暂占用而拒绝访问，退避重试。"""
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(min(0.05 * 2 ** attempt, 0.5))


def export_bundle(t, dest):
    """文件夹捆绑导出：代码平铺，资源复制到 resources/<资源键>/。"""
    dest = pathlib.Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = pathlib.Path(tempfile.mkdtemp(
        prefix=f'.{dest.name}.', dir=dest.parent))
    backup = None
    try:
        mods = _ordered_dependency_paths(t)
        for name, path in mods:
            (staging / path.name).write_text(
                _export_module_src(name, path), encoding='utf-8')
        view_src = _export_view_src(t)
        (staging / t['view']).write_text(view_src, encoding='utf-8')
        if t['readme']:
            shutil.copy2(tool_path(t, 'readme'), staging / t['readme'])
        for key, source in resource_entries(t):
            target = staging / 'resources' / key
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        if dest.exists():
            backup = pathlib.Path(tempfile.mkdtemp(
                prefix=f'.{dest.name}.old-', dir=dest.parent))
            backup.rmdir()
            _replace_path(dest, backup)
        try:
            _replace_path(staging, dest)
        except Exception:
            if backup is not None:
                _replace_path(backup, dest)
                backup = None
            raise
        if backup is not None:
            shutil.rmtree(backup, ignore_errors=True)
            backup = None
        return dest
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


# ---------------- 打包为 exe（PyInstaller） ----------------
def exe_ready(executable=None):
    """所选解释器是否可用 PyInstaller（与运行子进程同一解释器）。"""
    if _same_executable(executable):
        try:
            return importlib.util.find_spec('PyInstaller') is not None
        except (ImportError, ValueError):
            return False
    try:
        p = subprocess.run([executable, '-c', 'import PyInstaller'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return False
    return p.returncode == 0


def exe_path(name, out_dir):
    """打包产物 exe 路径（Windows 加 .exe 后缀）。"""
    suffix = '.exe' if os.name == 'nt' else ''
    return pathlib.Path(out_dir) / f'{name}{suffix}'


def _exe_argv(t, single, out_dir, executable=None):
    """构造 PyInstaller 命令行：单文件 + 无控制台窗口，产物落在 out_dir。

    先由 export_single 生成自包含单文件（核心/uiKit/funcKit 已内联），PyInstaller
    只需分析这一个脚本，无需再拼本地模块路径。--distpath 直接输出到 out_dir。
    """
    out_dir = pathlib.Path(out_dir)
    return [executable or sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
            '--onefile', '--windowed', '--name', t['name'],
            '--distpath', str(out_dir),
            '--workpath', str(out_dir / f'{t["name"]}_build'),
            '--specpath', str(out_dir),
            str(single)]


def spawn_exe(t, out_dir, executable=None):
    """导出单文件后用 PyInstaller 打包为 exe；返回登记进 RUNNING 的子进程。

    子进程 stdout 合并捕获（无控制台窗口），由视图线程逐行回传输出队列。
    产物 exe 位于 exe_path(t['name'], out_dir)。
    """
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    single = export_single(t, out_dir / f'{t["name"]}.py')
    argv = _exe_argv(t, single, out_dir, executable)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONUNBUFFERED='1')
    p = subprocess.Popen(argv, cwd=str(out_dir),
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding='utf-8', errors='replace',
                         env=env, creationflags=subprocess.CREATE_NO_WINDOW)
    return track(p, t['name'], 'exe')


# ---------------- 文件结构调整 ----------------
def restructure(t, nested=True):
    """移动核心、视图、文档及辅助脚本目录。"""
    src = tool_dir(t)
    target = (ROOT / t['group'] / t['name']) if nested \
        else (ROOT / t['group'])
    if src == target:
        return target
    dict_name = t.get('dict')
    dict_file = (dict_name and (src / dict_name).is_file())
    files = [t['core'], t['view']] + ([dict_name] if dict_file else [])
    files += [t['readme']] if t['readme'] else []
    aux_counts = {}
    for tool in TOOLS:
        if tool['group'] != t['group']:
            continue
        for name in tool.get('aux_dirs', []):
            aux_counts[name] = aux_counts.get(name, 0) + 1
    aux_map = {}
    for name in t.get('aux_dirs', []):
        if aux_counts.get(name, 1) > 1:
            continue
        aux_map[name] = name
    aux_dirs = [name for name in aux_map if (src / name).is_dir()]
    destinations = files + [aux_map[name] for name in aux_dirs]
    for name in destinations:
        if (target / name).exists():
            raise FileExistsError(f'{target / name} 已存在，拒绝覆盖')
    target.mkdir(parents=True, exist_ok=True)
    vpath = src / t['view']
    vsrc = vpath.read_text(encoding='utf-8')
    if _SYS_PATH_RE.search(vsrc) or _AUX_PATH_RE.search(vsrc):
        vsrc = _with_depth(vsrc, len(target.relative_to(ROOT).parts) + 1)
        vsrc = _with_aux_depth(vsrc, 1, aux_map)
        _write_source(vpath, vsrc)
    for name in [t['core']] + ([dict_name] if dict_file else []):
        path = src / name
        text = path.read_text(encoding='utf-8')
        depth = len(target.relative_to(ROOT).parts) + 1
        rewritten = _with_depth(_with_aux_depth(text, 1, aux_map), depth)
        if rewritten != text:
            _write_source(path, rewritten)
    for name in aux_dirs:
        for path in (src / name).rglob('*.py'):
            text = path.read_text(encoding='utf-8')
            destination = target / aux_map[name] / path.relative_to(src / name)
            depth = len(destination.relative_to(ROOT).parts)
            rewritten = _with_depth(_with_aux_depth(text, 1, aux_map), depth)
            if rewritten != text:
                _write_source(path, rewritten)
    for name in files:
        shutil.move(str(src / name), str(target / name))
    for name in aux_dirs:
        shutil.move(str(src / name), str(target / aux_map[name]))
    return target


def restructure_all(nested=True):
    """批量调整全部工具结构，返回实际移动的工具名列表。"""
    moved = []
    for name in [t['name'] for t in TOOLS]:
        t = BY_NAME.get(name)
        if t is None:
            continue
        target = (ROOT / t['group'] / name) if nested \
            else (ROOT / t['group'])
        if tool_dir(t) == target:
            continue
        restructure(t, nested)
        moved.append(name)
    refresh()
    return moved


# ---------------- Python 数据文件与导出记录 ----------------
def read_python_data(path, name, default=None):
    """安全读取 Python 数据文件中的字面量赋值，不执行模块代码。"""
    try:
        tree = ast.parse(pathlib.Path(path).read_text(encoding='utf-8'))
    except (OSError, SyntaxError):
        return default
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == name
                for target in node.targets):
            try:
                return ast.literal_eval(node.value)
            except (ValueError, TypeError):
                return default
    return default


def write_python_data(path, name, value):
    """把数据写成可安全读取的 Python 字面量模块。"""
    write_python_data_file(path, {name: value})


def write_python_data_file(path, values):
    """把多个字面量赋值写入同一个数据文件。"""
    text = ''.join(
        f'{name} = {pprint.pformat(value, width=88, sort_dicts=False)}\n'
        for name, value in values.items())
    pathlib.Path(path).write_text(text, encoding='utf-8')


KIND_LABEL = {'single': '单文件', 'bundle': '文件夹', 'exe': 'exe'}
EXPORTS_FILE = _HERE / 'managerExports.py'
LEGACY_EXPORTS_FILE = _HERE / 'managerExports.json'
README_FILE = _HERE / 'managerReadme.md'
EXPORTS = []


def _valid_exports(raw):
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)
            and all(isinstance(r.get(k), str)
                    for k in ('name', 'kind', 'path'))
            and r['kind'] in KIND_LABEL]


def save_exports():
    write_python_data(EXPORTS_FILE, 'EXPORTS', EXPORTS)


def load_exports():
    """载入导出记录；首次运行可迁移旧 JSON，之后只认 Python 数据文件。"""
    path = pathlib.Path(EXPORTS_FILE)
    legacy = pathlib.Path(LEGACY_EXPORTS_FILE)
    migrate = not path.exists() and legacy.exists()
    if migrate:
        try:
            raw = json.loads(legacy.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raw = []
    else:
        raw = read_python_data(path, 'EXPORTS', [])
    EXPORTS[:] = _valid_exports(raw)
    prune_exports()
    if migrate:
        save_exports()


def prune_exports():
    """删除路径已不存在的记录（有变化立即落盘）。"""
    live = [r for r in EXPORTS if pathlib.Path(r['path']).exists()]
    if len(live) != len(EXPORTS):
        EXPORTS[:] = live
        save_exports()
    return EXPORTS


def record_export(name, kind, path):
    """记录一次导出（同路径覆盖旧记录），立即落盘。"""
    rec = {'name': name, 'kind': kind, 'path': str(path)}
    EXPORTS[:] = [r for r in EXPORTS if r['path'] != rec['path']]
    EXPORTS.append(rec)
    save_exports()
    return rec


def export_label(r):
    return f"{r['name']} ({KIND_LABEL[r['kind']]})  —  {r['path']}"


def reveal(path):
    """在资源管理器中打开指定目录。"""
    os.startfile(str(path))


_CHAPTER1_RE = re.compile(r'^## 1\.[^\n]*\n.*?(?=^## )', re.M | re.S)


def _readme_chapter():
    """第一章工具列表：与左树同格式（分组标题 + 自诉简介）。"""
    parts = ['## 1. 工具列表\n\n'
             '本章由 manager 关闭时自动写入，格式与左侧工具树一致：\n'
             '二级标题为各子文件夹与已导出工具；标题下是由 TOOL_INFO 生成的\n'
             '简介列表，已导出工具下仅列名称与路径。\n\n']
    groups = {}
    for t in TOOLS:
        groups.setdefault(t['group'] or '（根目录）', []).append(t)
    for g, ts in groups.items():
        parts.append(f'### {g}\n')
        parts.extend(f"- {t['name']}  —  {t['desc']}\n" for t in ts)
        parts.append('\n')
    if EXPORTS:
        parts.append('### 已导出工具\n')
        parts.extend(f'- {export_label(r)}\n' for r in EXPORTS)
        parts.append('\n')
    return ''.join(parts)


def sync_readme():
    """重写 managerReadme.md 第一章（manager 关闭时调用）。"""
    prune_exports()
    p = pathlib.Path(README_FILE)
    text = p.read_text(encoding='utf-8') if p.exists() else ''
    chapter = _readme_chapter()
    if _CHAPTER1_RE.search(text):
        new = _CHAPTER1_RE.sub(lambda m: chapter, text, count=1)
    else:
        new = chapter + text
    if new != text:
        p.write_text(new, encoding='utf-8')
    return p


load_exports()


# ---------------- 自测 ----------------
def _self_test():
    import py_compile

    ok = 0

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print(f'  OK {name}')

    check('扫描发现工具', len(TOOLS) >= 1 and len(BY_NAME) == len(TOOLS))
    check('工具三件/两件齐全', all(
        tool_path(t, 'core').exists() and tool_path(t, 'view').exists()
        for t in TOOLS))
    check('自诉字典 desc 齐全', all(t['desc'] for t in TOOLS))
    check('manager/uiKit 不入表',
          'manager' not in BY_NAME and 'uiKit' not in BY_NAME)
    check('group 为顶层文件夹', all(
        t['group'] == (t['dir'].split('/')[0] if t['dir'] else '')
        for t in TOOLS))

    # ---- 环境发现与检测 ----
    environments = discover_environments()
    check('环境发现包含且优先当前解释器',
          environments and environments[0]['current']
          and pathlib.Path(environments[0]['path']).resolve()
          == pathlib.Path(sys.executable).resolve())
    check('环境发现路径去重', len({e['key'] for e in environments})
          == len(environments))
    check('环境发现过滤 WindowsApps 别名',
          all('windowsapps' not in e['path'].casefold()
              for e in environments))
    home = pathlib.Path(tempfile.mkdtemp(prefix='mgr_conda_'))
    try:
        listing = home / '.conda' / 'environments.txt'
        listing.parent.mkdir(parents=True)
        live = home / 'envs' / 'demo'
        live.mkdir(parents=True)
        listing.write_text(f'# 注释\n\n{live}\n{live}\n{home / "gone"}\n',
                           encoding='utf-8')
        prefixes = _conda_env_prefixes(home)
        check('环境发现解析 environments.txt',
              prefixes[0] == live and prefixes.count(live) == 1
              and (home / 'gone') not in prefixes)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    check('显式当前解释器依赖检测一致',
          check_env({'requires': ['numpy']}, sys.executable) == [])
    check('无 requires 视为就绪', check_env({'requires': []}) == [])
    check('已装模块不误报', check_env({'requires': ['numpy']}) == [])
    check('缺失模块被检出',
          check_env({'requires': ['__no_such_pkg_zzz__']})
          == ['__no_such_pkg_zzz__'])
    if 'scipyDist' in BY_NAME:
        check('scipyDist requires 含 scipy',
              'scipy' in BY_NAME['scipyDist']['requires'])
        check('scipyDist 环境检测结果为布尔一致',
              check_env(BY_NAME['scipyDist']) ==
              ([] if importlib.util.find_spec('scipy')
               else ['scipy']))
    if 'electronCloud' in BY_NAME:
        check('electronCloud 位于 Physics 且依赖 Core/Dict/uiKit',
              BY_NAME['electronCloud']['group'] == 'Physics'
              and BY_NAME['electronCloud']['dir'] == 'Physics/electronCloud'
              and {'electronCloudCore', 'electronCloudDict', 'uiKit'}
              <= set(deps(BY_NAME['electronCloud'])))
        check('electronCloud requires 含 numpy/scipy',
              {'numpy', 'scipy'} <= set(BY_NAME['electronCloud']['requires']))
        check('electronCloud 环境检测结果一致',
              check_env(BY_NAME['electronCloud']) ==
              [m for m in BY_NAME['electronCloud']['requires']
               if importlib.util.find_spec(m) is None])

    for pilot in ('curveTrace', 'sortTrace', 'surfaceQuadrics', 'gain', 'electronCloud'):
        if pilot in BY_NAME and BY_NAME[pilot].get('dict'):
            check(f'{pilot} 优先识别 Core 且 Core/Dict 进入依赖闭包',
                  BY_NAME[pilot]['core'] == pilot + 'Core.py'
                  and {pilot + 'Core', pilot + 'Dict'}
                  <= set(deps(BY_NAME[pilot])))

    # 文件夹/工具变化：临时探针目录应被发现，删除后应消失
    probe = ROOT / 'scanprobe'
    try:
        probe.mkdir()
        (probe / 'probe.py').write_text(
            '"""探针核心。"""\n'
            "TOOL_INFO = {'desc': '探针工具', 'features': ['甲', '乙']}\n",
            encoding='utf-8')
        (probe / 'probeGUI.py').write_text(
            '"""探针视图。"""\nimport probe\n', encoding='utf-8')
        refresh()
        t = BY_NAME.get('probe')
        check('新文件夹工具被发现',
              t is not None and t['dir'] == 'scanprobe'
              and t['desc'] == '探针工具' and t['features'] == ['甲', '乙']
              and t['readme'] is None)
        check('无 readme 时文档回退', '暂无' in readme_text(t))
        (probe / 'probeReadme.md').write_text('# 探针\n', encoding='utf-8')
        refresh()
        check('补 readme 后被识别', BY_NAME['probe']['readme']
              == 'probeReadme.md')
    finally:
        shutil.rmtree(probe, ignore_errors=True)
        refresh()
    check('删除文件夹后工具消失', 'probe' not in BY_NAME)

    try:
        probe.mkdir()
        (probe / 'engine.py').write_text(
            '"""异名核心。"""\nfrom helper import VALUE\n'
            "TOOL_INFO = {'desc': 'GUI 探针', 'features': []}\n",
            encoding='utf-8')
        (probe / 'helper.py').write_text('VALUE = 3\n', encoding='utf-8')
        (probe / 'demoGUI.py').write_text('import engine\n', encoding='utf-8')
        (probe / 'demoReadme.md').write_text('# GUI\n', encoding='utf-8')
        refresh()
        t = BY_NAME.get('demo')
        check('GUI 后缀反推异名核心与视图 Readme',
              t is not None and t['core'] == 'engine.py'
              and t['view'] == 'demoGUI.py' and t['readme'] == 'demoReadme.md'
              and t['desc'] == 'GUI 探针' and t['dict'] is None)
        check('GUI 探针辅助模块进入依赖闭包',
              {'engine', 'helper'} <= set(deps(t)))
        current_view = 'demoGUI.py'
        for suffix in ('gUi', 'GUI'):
            next_view = f'demo{suffix}.py'
            (probe / current_view).rename(probe / next_view)
            current_view = next_view
            refresh()
            t = BY_NAME.get('demo')
            check(f'{suffix} GUI 后缀大小写不敏感',
                  t is not None and t['view'] == f'demo{suffix}.py')
        (probe / 'demoDict.py').write_text(
            'VALUE = 4\n', encoding='utf-8')
        (probe / current_view).write_text(
            'import engine\nimport demoDict\n', encoding='utf-8')
        refresh()
        t = BY_NAME.get('demo')
        check('可选 Dict 被识别并进入依赖闭包',
              t is not None and t['dict'] == 'demoDict.py'
              and 'demoDict' in deps(t))
    finally:
        shutil.rmtree(probe, ignore_errors=True)
        refresh()

    optics = {name: tool for name, tool in BY_NAME.items()
              if tool['group'] == 'Optics'}
    tool_names = set(BY_NAME)
    check('光学工具依赖不跨工具私有模块', all(
        not (set(deps(tool)) & (tool_names - {name}))
        and not any(path.relative_to(ROOT).parts[:2] == ('Optics', other)
                    for path in _dependency_paths(tool).values()
                    for other in tool_names if other != name)
        for name, tool in optics.items()))
    if 'rateEq' in optics:
        check('rateEq 纵模机制内聚在工具核心',
              {'rateEq', 'uiKit'} <= set(deps(optics['rateEq']))
              and not {'opticsKit', 'gain'} & set(deps(optics['rateEq'])))
    if 'interfere' in optics:
        check('interfere 仅依赖通用颜色与面板组件',
              {'interfere', 'colorKit', 'uiKit'}
              <= set(deps(optics['interfere'])))
    if 'foxLi' in optics:
        check('foxLi 不含 spectrum 且使用通用面板',
              'spectrum' not in deps(optics['foxLi'])
              and {'foxLi', 'uiKit'} <= set(deps(optics['foxLi'])))
    if 'spectrum' in optics:
        check('spectrum 使用通用颜色插值和面板',
              {'spectrum', 'colorKit', 'uiKit'}
              <= set(deps(optics['spectrum'])))
    if 'raypath' in BY_NAME:
        check('raypath 含 uiKit 帮助组件',
              {'raypath', 'themeKit', 'uiKit'} <= set(deps(BY_NAME['raypath'])))
    if 'rot' in BY_NAME:
        check('rot 含 uiKit 与 resourceKit',
              {'rot', 'uiKit', 'resourceKit'} <= set(deps(BY_NAME['rot'])))
    if 'fourier' in BY_NAME:
        check('普通 GUI 工具可独立迁移', not BY_NAME['fourier'].get('shared_view'))
    for name in ('sortTrace', 'graphTrace', 'optTrace'):
        if name in BY_NAME:
            t = BY_NAME[name]
            core_name = name + 'Core' if t.get('dict') else name
            check(f'{name} 位于 Algorithm 且依赖核心/uiKit',
                  t['group'] == 'Algorithm' and t['dir'] == f'Algorithm/{name}'
                  and {core_name, 'uiKit'} <= set(deps(t)))
    if 'graphTrace' in BY_NAME:
        check('graphTrace 可选图库不列为必缺依赖',
              not {'networkx', 'rustworkx'} & set(BY_NAME['graphTrace']['requires']))
        check('graphTrace 辅助模块全部纳入依赖',
              {'graphTraceCatalog', 'graphTraceBackends', 'graphTraceGeometry'}
              <= set(deps(BY_NAME['graphTrace'])))
        check('graphTrace 平铺迁移识别辅助目录',
              BY_NAME['graphTrace']['aux_dirs'] == ['graphTraceCore'])
    if 'optTrace' in BY_NAME:
        check('optTrace 不强制 SciPy 依赖',
              'scipy' not in BY_NAME['optTrace']['requires'])
        check('optTrace 分类算法辅助模块全部纳入依赖',
              {'EvolutionOptimizers', 'ScipyOptimizers', 'SwarmOptimizers',
               'StochasticOptimizers', 'LocalOptimizers'} <= set(deps(BY_NAME['optTrace'])))
        check('optTrace 平铺迁移识别辅助目录',
              BY_NAME['optTrace']['aux_dirs'] == ['optTraceCore'])
    for name in ('PlotTest', 'TextTest'):
        if name in BY_NAME:
            tool = BY_NAME[name]
            check(f'{name} 为 FuncTest 下普通工具',
                  tool['group'] == 'FuncTest'
                  and tool['dir'] == f'FuncTest/{name}'
                  and tool['core'] == f'{name}.py'
                  and tool['view'] == f'{name}GUI.py'
                  and not tool.get('shared_view'))
            check(f'{name} 拥有工具专属 Core 目录',
                  tool['aux_dirs'] == [f'{name}Core']
                  and (tool_dir(tool) / f'{name}Core').is_dir())
            check(f'{name} 静态依赖注册表与标准库 provider',
                  {('plotProviders' if name == 'PlotTest' else 'textProviders'),
                   'testProviders', 'stdLibTest', 'funcKit', 'uiKit'}
                  <= set(deps(tool)))
            owned = _dependency_paths(tool)
            check(f'{name} 同名 provider 归属本工具 Core',
                  all(owned[key].parent == tool_dir(tool) / f'{name}Core'
                      for key in ('numpyTest', 'stdLibTest', 'TestTest',
                                  'testProviders')))
            check(f'{name} 环境就绪', check_env(tool) == [])
    if 'PlotTest' in BY_NAME:
        check('PlotTest 含全部绘图 provider',
              {'numpyTest', 'ScipySpecialTest', 'ScipyStatsTest', 'TestTest'}
              <= set(deps(BY_NAME['PlotTest'])))
        order = _ordered_deps(BY_NAME['PlotTest'])
        check('PlotTest 导出顺序先引擎后 provider 与注册表',
              order.index('funcKit') < order.index('numpyTest')
              < order.index('plotProviders') < order.index('PlotTest'))
    if 'TextTest' in BY_NAME:
        text_deps = set(deps(BY_NAME['TextTest']))
        check('TextTest 不引入 SciPy 专用 provider',
              not {'ScipySpecialTest', 'ScipyStatsTest'} & text_deps)
        check('TextTest 不借用 PlotTest 视图',
              not {'testViewKit', 'funcTestRender'} & text_deps)
    check('FuncTest 虚拟入口已移除', 'FuncTest' not in BY_NAME)
    if 'ImgTest' in BY_NAME:
        check('ImgTest 使用公共视图层且不借用 PlotTest 私有模块',
              BY_NAME['ImgTest']['aux_dirs'] == ['ImgTestCore']
              and {'ImgTest', 'imgProviders', 'testViewKit', 'uiKit'}
              <= set(deps(BY_NAME['ImgTest']))
              and _dependency_paths(BY_NAME['ImgTest'])['testViewKit'].parent
              == ROOT / 'utils' / 'kits')

    if 'LibTest' in BY_NAME:
        tool = BY_NAME['LibTest']
        check('LibTest 为 FuncTest 下普通工具且可选 Dict 完整',
              tool['group'] == 'FuncTest' and tool['dir'] == 'FuncTest/LibTest'
              and tool['core'] == 'LibTest.py' and tool['view'] == 'LibTestGUI.py'
              and tool['dict'] == 'LibTestDict.py'
              and tool['readme'] == 'LibTestReadme.md'
              and tool['aux_dirs'] == ['LibTestCore'])
        check('LibTest 动态检查核心与共享视图进入依赖闭包',
              {'LibTest', 'LibTestDict', 'libInspector', 'funcKit',
               'testViewKit', 'funcTestRender', 'uiKit'} <= set(deps(tool)))
        owned = _dependency_paths(tool)
        check('LibTest 动态检查核心归属工具 Core',
              owned['libInspector'].parent == tool_dir(tool) / 'LibTestCore'
              and owned['testViewKit'].parent == ROOT / 'utils' / 'kits')
        order = _ordered_deps(tool)
        check('LibTest 导出顺序先引擎后动态核心与入口',
              order.index('funcKit') < order.index('libInspector')
              < order.index('LibTest'))
        check('LibTest 环境就绪', check_env(tool) == [])

    if 'codecBox' in BY_NAME:
        tool = BY_NAME['codecBox']
        check('codecBox 为 Tools 下普通工具且可选库不列为必缺依赖',
              tool['group'] == 'Tools' and tool['dir'] == 'Tools/codecBox'
              and tool['core'] == 'codecBox.py'
              and tool['view'] == 'codecBoxGUI.py'
              and not tool['requires']
              and {'codecBox', 'uiKit', 'themeKit'} <= set(deps(tool)))

    if 'remotePlot' in BY_NAME:
        tool = BY_NAME['remotePlot']
        check('remotePlot 为 Tools 下普通工具且依赖声明完整',
              tool['group'] == 'Tools' and tool['dir'] == 'Tools/remotePlot'
              and tool['core'] == 'remotePlot.py'
              and tool['view'] == 'remotePlotGUI.py'
              and tool['aux_dirs'] == ['remotePlotCore']
              and {'numpy', 'matplotlib'} <= set(tool['requires'])
              and {'remotePlot', 'remoteProtocol', 'remoteServer',
                   'remoteRenderer', 'uiKit', 'themeKit'} <= set(deps(tool)))

    if all(name in BY_NAME for name in ('wordCloud', 'rot', 'ImgTest')):
        check('资源目录划分为 imgs 与 texts',
              (RESOURCES_ROOT / 'imgs').is_dir()
              and (RESOURCES_ROOT / 'texts').is_dir()
              and not any((RESOURCES_ROOT / old).exists()
                          for old in ('rot', 'wordCloud', '_archive')))
        check('wordCloud 内嵌资源来自 texts 与 imgs',
              [key for key, _ in resource_entries(BY_NAME['wordCloud'])]
              == ['imgs/maoMask.png', 'texts/maoSelectedWorksVol1.txt'])
        check('rot 内嵌资源定位到 imgs/earth.png',
              [key for key, _ in resource_entries(BY_NAME['rot'])]
              == ['imgs/earth.png'])
        check('ImgTest 共享 imgs 目录并含 earth.png',
              'imgs/earth.png' in {key for key, _ in
                                   resource_entries(BY_NAME['ImgTest'])})

    picks = [BY_NAME[n] for n in ('spectrum', 'rateEq', 'gain', 'rot', 'fourier',
                                  'sortTrace', 'graphTrace', 'optTrace',
                                  'electronCloud', 'PlotTest', 'TextTest', 'ImgTest',
                                  'LibTest', 'codecBox', 'remotePlot')
             if n in BY_NAME] or TOOLS[:2]
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        for t in picks:
            name = t['name']
            f = export_single(t, td / f'{name}_standalone.py')
            py_compile.compile(str(f), doraise=True)
            src = f.read_text(encoding='utf-8')
            if name == 'ImgTest':
                check('ImgTest 单文件 provider 保留模块身份',
                      "def _ns_numpyImgTest():\n    __name__ = 'numpyImgTest'"
                      in src)
            if name == 'LibTest':
                check('LibTest 单文件内联动态检查核心与字典',
                      "def _ns_libInspector():" in src
                      and "def _ns_LibTestDict():" in src
                      and 'import LibTestDict as cfg' in src)
            check(f'{name} 单文件无 main 守卫残留',
                  src.count("if __name__ == '__main__':\n    _self_test()")
                  == 0)
            check(f'{name} 单文件视图守卫保留',
                  "if __name__ == '__main__':" in src or
                  'if __name__ == "__main__":' in src)
            check(f'{name} 单文件无视图路径补丁残留',
                  'sys.path.insert' not in _export_view_src(t))
            check(f'{name} 单文件无可剥离模块路径补丁',
                  not _SYS_PATH_RE.search(src) and not _GROUP_PATH_RE.search(src)
                  and not _AUX_PATH_RE.search(src))
            entries = resource_entries(t)
            payload = _resource_payload(t)
            check(f'{name} 内嵌资源键与声明一致',
                  set(payload) == {key for key, _ in entries})
            b = export_bundle(t, td / f'{name}_bundle')
            expect = {path.name for _, path in _ordered_dependency_paths(t)} | {t['view']}
            if t['readme']:
                expect.add(t['readme'])
            if entries:
                expect.add('resources')
            check(f'{name} 捆绑文件齐全',
                  {p.name for p in b.iterdir()} == expect)
            if entries:
                check(f'{name} 捆绑资源逐文件复制',
                      {(b / 'resources' / key).is_file()
                       for key, _ in entries} == {True})
            py_compile.compile(str(b / t['view']), doraise=True)

        repeat = export_bundle(picks[0], td / 'repeat_bundle')
        stale = repeat / 'stale.py'
        stale.write_text('# stale\n', encoding='utf-8')
        export_bundle(picks[0], repeat)
        check('重复捆绑导出清理旧文件', not stale.exists())

        stats_tool = picks[0]
        stats = code_stats(stats_tool)
        expected_paths = {path.relative_to(ROOT).as_posix()
                          for _, path in _ordered_dependency_paths(stats_tool)}
        expected_paths.add(pathlib.Path(
            tool_path(stats_tool, 'view')).relative_to(ROOT).as_posix())
        check('代码统计覆盖核心视图与依赖且合计正确',
              {row['path'] for row in stats['files']} == expected_paths
              and all(row['total'] == row['code'] + row['comment'] + row['blank']
                      for row in stats['files'])
              and all(row['bytes'] == (ROOT / row['path']).stat().st_size
                      for row in stats['files'])
              and all(stats['total'][key] == sum(row[key] for row in stats['files'])
                      for key in ('total', 'code', 'comment', 'blank', 'bytes')))
        report = code_stats_markdown(stats_tool)
        check('代码统计 Markdown 含明细与合计',
              report.startswith('# 代码统计')
              and '| 文件 | 总行数 | 代码行 | 注释行 | 空行 | 字节 |' in report
              and '| **合计** |' in report
              and code_stats_markdown(stats_tool, 'en').startswith(
                  '# Code statistics'))
        text_report = code_stats_text(stats_tool)
        check('代码统计文本框为纯文本且与 Markdown 不同',
              text_report.startswith('代码统计 —')
              and not text_report.startswith('#')
              and '|' not in text_report
              and text_report != report
              and code_stats_text(stats_tool, 'en').startswith('Code statistics —'))
        stat_file, saved_report = export_code_stats(
            stats_tool, td / f'{stats_tool["name"]}_code_stats.md')
        check('代码统计导出文件与输出一致',
              stat_file.read_text(encoding='utf-8') == saved_report == report)
        global_stats = all_code_stats()
        unique_paths = {row['path'] for row in global_stats['files']}
        summed_paths = {row['path'] for item in global_stats['tools']
                        for row in code_stats(BY_NAME[item['name']])['files']}
        check('全局统计覆盖全部工具且共享文件只计一次',
              len(global_stats['tools']) == len(TOOLS)
              and unique_paths == summed_paths
              and len(unique_paths) == len(global_stats['files'])
              and all(global_stats['total'][key] ==
                      sum(row[key] for row in global_stats['files'])
                      for key in ('total', 'code', 'comment', 'blank', 'bytes')))
        global_report = all_code_stats_markdown()
        check('全局统计 Markdown 含工具汇总与唯一文件明细',
              global_report.startswith('# 代码统计')
              and '| 工具 | 文件数 |' in global_report
              and all(f'`{row["path"]}`' in global_report
                      for row in global_stats['files'])
              and all_code_stats_markdown(language='en').startswith(
                  '# Code statistics'))
        global_text = all_code_stats_text()
        check('全局统计文本框含总代码行数与总字节数',
              global_text.startswith('代码统计')
              and f"总行数：{global_stats['total']['total']}" in global_text
              and f"代码行：{global_stats['total']['code']}" in global_text
              and f"字节：{global_stats['total']['bytes']}" in global_text
              and '|' not in global_text
              and global_text != global_report)
        check('全局统计 Markdown 含总代码行数与总字节数',
              f"- 总行数：{global_stats['total']['total']}" in global_report
              and f"- 代码行：{global_stats['total']['code']}" in global_report
              and f"- 字节：{global_stats['total']['bytes']}" in global_report)
        global_file, saved_global = export_all_code_stats(
            td / 'global_code_stats.md')
        check('全局统计导出文件与输出一致',
              global_file.read_text(encoding='utf-8') == saved_global
              == global_report)

    # ---- 打包为 exe（仅校验命令构造，不实际跑 PyInstaller 以免拖慢自测） ----
    check('exe 就绪检测为布尔', isinstance(exe_ready(), bool))
    _t0 = picks[0]
    argv = _exe_argv(_t0, pathlib.Path('o') / f'{_t0["name"]}.py',
                     pathlib.Path('o'))
    check('exe 命令用当前解释器 -m PyInstaller',
          argv[0] == sys.executable and argv[1:3] == ['-m', 'PyInstaller'])
    check('exe 命令单文件+无控制台',
          '--onefile' in argv and '--windowed' in argv)
    check('exe 命令含工具名',
          '--name' in argv and argv[argv.index('--name') + 1] == _t0['name'])
    check('exe 命令产物落 out_dir 且脚本收尾',
          argv[argv.index('--distpath') + 1] == 'o'
          and argv[-1] == str(pathlib.Path('o') / f'{_t0["name"]}.py'))
    check('exe 产物名带扩展',
          exe_path('foo', 'o').name ==
          ('foo.exe' if os.name == 'nt' else 'foo'))

    # ---- 进程注册 / 强制关闭 ----
    sleeper = subprocess.Popen(
        [sys.executable, '-c', 'import time;time.sleep(30)'],
        creationflags=subprocess.CREATE_NO_WINDOW)
    track(sleeper, 'sleeper', 'test')
    check('track 进入 running',
          any(e['name'] == 'sleeper' for e in running()))
    kill(next(e for e in running() if e['name'] == 'sleeper'))
    sleeper.wait(timeout=10)
    check('kill 后 sleeper 退出注册表',
          not any(e['name'] == 'sleeper' for e in running()))
    s2 = [subprocess.Popen(
        [sys.executable, '-c', 'import time;time.sleep(30)'],
        creationflags=subprocess.CREATE_NO_WINDOW) for _ in range(2)]
    for i, p in enumerate(s2):
        track(p, f'sleep{i}', 'gui')
    nkill = kill_all()
    for p in s2:
        p.wait(timeout=10)
    check('kill_all 关闭全部', nkill >= 2 and not running())

    # ---- 结构调整沙箱（平铺↔嵌套） ----
    depth2 = ('sys.path.insert(\n'
              '    0, str(pathlib.Path(__file__).resolve().parent.parent))\n')
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        old_root = ROOT
        old_ef, old_lf = EXPORTS_FILE, LEGACY_EXPORTS_FILE
        old_rf = README_FILE
        old_exports = list(EXPORTS)
        globals()['ROOT'] = td
        try:
            (td / 'G').mkdir()
            (td / 'G' / 'pb.py').write_text(
                '"""c"""\nfrom pbHelper import VALUE\n'
                'TOOL_INFO = {"desc": "d", "features": []}\n',
                encoding='utf-8')
            (td / 'G' / 'pbCore').mkdir()
            (td / 'G' / 'pbCore' / 'pbHelper.py').write_text(
                'VALUE = 1\n', encoding='utf-8')
            (td / 'G' / 'pbGUI.py').write_bytes(
                ('"""v"""\nimport pathlib\nimport sys\n' + depth2
                 + 'import pb\n').encode('utf-8'))
            (td / 'G' / 'pbReadme.md').write_text('# r\n', encoding='utf-8')
            refresh()
            t = BY_NAME['pb']
            check('平铺 dir/group', t['dir'] == 'G' and t['group'] == 'G')
            restructure(t, True)
            refresh()
            t = BY_NAME['pb']
            check('嵌套 dir=G/pb 且 group=G',
                  t['dir'] == 'G/pb' and t['group'] == 'G')
            check('嵌套三件套就位', all(
                (td / 'G' / 'pb' / f).exists()
                for f in ('pb.py', 'pbGUI.py', 'pbReadme.md')))
            check('嵌套辅助目录随工具迁移且依赖可见',
                  (td / 'G' / 'pb' / 'pbCore' / 'pbHelper.py').exists()
                  and 'pbHelper' in deps(t))
            v = (td / 'G' / 'pb' / 'pbGUI.py').read_text(encoding='utf-8')
            check('嵌套 sys.path 深度3', '.parent.parent.parent))' in v)
            f = export_single(t, td / 'pb_single.py')
            py_compile.compile(str(f), doraise=True)
            check('嵌套单文件剥离 sys.path',
                  'sys.path.insert' not in f.read_text(encoding='utf-8'))
            restructure(t, False)
            refresh()
            t = BY_NAME['pb']
            check('还原平铺', t['dir'] == 'G'
                  and (td / 'G' / 'pb.py').exists())
            check('平铺辅助目录保持独立',
                  (td / 'G' / 'pbCore' / 'pbHelper.py').exists()
                  and 'pbHelper' in deps(t))
            v = (td / 'G' / 'pbGUI.py').read_text(encoding='utf-8')
            check('平铺 sys.path 深度2',
                  '.parent.parent))' in v
                  and '.parent.parent.parent))' not in v)
            check('结构往返保持原视图 LF 换行',
                  b'\r\n' not in (td / 'G' / 'pbGUI.py').read_bytes())

            for name, value in (('qa', 'A'), ('qb', 'B')):
                d = td / 'G' / name
                core_dir = f'{name}Core'
                (d / core_dir).mkdir(parents=True)
                (d / f'{name}.py').write_text(
                    '"""c"""\nimport sys, pathlib\n'
                    f"sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / '{core_dir}'))\n"
                    'import shared\n'
                    f"TOOL_INFO = {{'desc': '{value}', 'features': []}}\n",
                    encoding='utf-8')
                (d / core_dir / 'shared.py').write_text(
                    f'VALUE = {value!r}\n', encoding='utf-8')
                (d / f'{name}GUI.py').write_text(
                    'import pathlib, sys\n'
                    f"sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / '{core_dir}'))\n"
                    f'import {name}\n', encoding='utf-8')
            refresh()
            for name, value in (('qa', 'A'), ('qb', 'B')):
                tool = BY_NAME[name]
                check(f'{name} 独立 Core 同名模块归属正确',
                      _dependency_paths(tool)['shared'].parent
                      == td / 'G' / name / f'{name}Core')
                single = export_single(tool, td / f'{name}_core.py')
                check(f'{name} 单文件使用本工具模块内容',
                      f'VALUE = {value!r}' in single.read_text(encoding='utf-8'))
                restructure(tool, False)
            refresh()
            for name in ('qa', 'qb'):
                check(f'{name} 平铺保持工具专属 Core 目录',
                      BY_NAME[name]['aux_dirs'] == [f'{name}Core']
                      and (td / 'G' / f'{name}Core' / 'shared.py').is_file()
                      and f"{name}Core" in (td / 'G' / f'{name}.py').read_text(
                          encoding='utf-8')
                      and f"resolve().parent / '{name}Core'" in (
                          td / 'G' / f'{name}GUI.py').read_text(encoding='utf-8')
                      and _dependency_paths(BY_NAME[name])['shared'].parent
                      == td / 'G' / f'{name}Core')
                restructure(BY_NAME[name], True)
            refresh()
            for name in ('qa', 'qb'):
                core_dir = f'{name}Core'
                core_text = (td / 'G' / name / f'{name}.py').read_text(
                    encoding='utf-8')
                view_text = (td / 'G' / name / f'{name}GUI.py').read_text(
                    encoding='utf-8')
                check(f'{name} 嵌套还原各自 Core',
                      BY_NAME[name]['aux_dirs'] == [core_dir]
                      and (td / 'G' / name / core_dir / 'shared.py').is_file()
                      and f" / '{core_dir}'" in core_text
                      and f"resolve().parent / '{core_dir}'" in view_text
                      and _dependency_paths(BY_NAME[name])['shared'].parent
                      == td / 'G' / name / core_dir)

            # ---- Python 数据文件、旧 JSON 迁移 / Readme 第一章同步 ----
            globals()['EXPORTS_FILE'] = td / 'exports.py'
            globals()['LEGACY_EXPORTS_FILE'] = td / 'legacy_exports.json'
            globals()['README_FILE'] = td / 'readme.md'
            (td / 'readme.md').write_text(
                '# t\n\n## 1. 工具列表\n\n占位\n\n## 2. 下一章\n\n正文\n',
                encoding='utf-8')
            EXPORTS[:] = []
            ef = td / 'pb_single.py'
            ef.write_text('pass\n', encoding='utf-8')
            legacy_rec = {'name': 'pb', 'kind': 'single', 'path': str(ef)}
            (td / 'legacy_exports.json').write_text(
                json.dumps([legacy_rec]), encoding='utf-8')
            load_exports()
            check('旧 JSON 迁移到 Python 数据文件',
                  EXPORTS == [legacy_rec]
                  and read_python_data(td / 'exports.py', 'EXPORTS')
                  == [legacy_rec])
            (td / 'legacy_exports.json').write_text('[]', encoding='utf-8')
            load_exports()
            check('Python 数据文件优先且忽略旧 JSON', EXPORTS == [legacy_rec])
            (td / 'exports.py').write_text(
                "EXPORTS = __import__('pathlib').Path('unsafe').exists()\n",
                encoding='utf-8')
            load_exports()
            check('Python 数据文件只读字面量不执行代码', EXPORTS == [])
            save_exports()
            record_export('pb', 'single', ef)
            check('导出记录 Python 落盘',
                  read_python_data(td / 'exports.py', 'EXPORTS')
                  == [{'name': 'pb', 'kind': 'single', 'path': str(ef)}])
            sync_readme()
            md = (td / 'readme.md').read_text(encoding='utf-8')
            check('Readme 第一章分组与简介',
                  '### G\n- pb  —  d\n' in md
                  and '## 2. 下一章\n\n正文' in md)
            check('Readme 已导出工具名称与路径',
                  '### 已导出工具\n' in md and str(ef) in md)
            ef.unlink()
            sync_readme()
            md = (td / 'readme.md').read_text(encoding='utf-8')
            check('失效导出删除并同步第一章',
                  not EXPORTS and '### 已导出工具' not in md
                  and read_python_data(td / 'exports.py', 'EXPORTS') == [])
            load_exports()
            check('load_exports 空表往返', EXPORTS == [])
        finally:
            globals()['ROOT'] = old_root
            globals()['EXPORTS_FILE'] = old_ef
            globals()['LEGACY_EXPORTS_FILE'] = old_lf
            globals()['README_FILE'] = old_rf
            EXPORTS[:] = old_exports
            refresh()
    print(f'MANAGER_SELFTEST_OK {ok}')


if __name__ == '__main__':
    _self_test()