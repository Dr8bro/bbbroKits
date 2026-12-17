"""managerSettings — Manager GUI 配置持久化、环境缓存与文案翻译。

同时负责把 utils/kits 与 utils/manager 加入 sys.path；其余 GUI 模块只需先
import managerSettings，即可直接 import manager / themeKit / uiKit。
"""
import json
import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
UTILS_ROOT = _HERE.parent
ROOT = UTILS_ROOT.parent
KITS_DIR = UTILS_ROOT / 'kits'
for _path in (_HERE, KITS_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import manager as mg
from managerTexts import EN, ZH

LANGUAGE_FILE = _HERE / 'managerConfig.py'
LEGACY_LANGUAGE_FILE = _HERE / 'managerConfig.json'


def load_language():
    if LANGUAGE_FILE.exists():
        value = mg.read_python_data(LANGUAGE_FILE, 'LANGUAGE')
        return value if isinstance(value, str) else None
    if LEGACY_LANGUAGE_FILE.exists():
        try:
            value = json.loads(
                LEGACY_LANGUAGE_FILE.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        language = value.get('language') if isinstance(value, dict) else None
        if language in ('zh', 'en'):
            save_language(language)
        return language
    return None


def save_language(language):
    save_config(LANGUAGE=language)


CONFIG_NAMES = ('LANGUAGE', 'ENVIRONMENTS')


def save_config(**values):
    current = {name: mg.read_python_data(LANGUAGE_FILE, name)
               for name in CONFIG_NAMES}
    current = {name: value for name, value in current.items()
               if value is not None}
    current.update(values)
    mg.write_python_data_file(LANGUAGE_FILE, current)


def save_environment_cache(environments):
    save_config(ENVIRONMENTS=[
        {'name': e['name'], 'path': e['path'], 'kind': e['kind']}
        for e in environments])


def _path_key(path):
    try:
        return str(pathlib.Path(path).resolve()).casefold()
    except OSError:
        return str(pathlib.Path(path).absolute()).casefold()


def environment_cache():
    """读取上次缓存的环境列表；剔除失效路径并标记当前解释器。"""
    raw = mg.read_python_data(LANGUAGE_FILE, 'ENVIRONMENTS', [])
    current_key = _path_key(sys.executable)
    cached, seen = [], set()
    for entry in raw if isinstance(raw, list) else []:
        if not (isinstance(entry, dict)
                and all(isinstance(entry.get(key), str)
                        for key in ('name', 'path', 'kind'))):
            continue
        key = _path_key(entry['path'])
        if key in seen or not pathlib.Path(entry['path']).is_file():
            continue
        seen.add(key)
        cached.append({'key': key, 'name': entry['name'],
                       'path': entry['path'], 'kind': entry['kind'],
                       'current': key == current_key})
    return cached


def translate(language, key, **values):
    language = language if language in ('zh', 'en') else 'zh'
    table = EN if language == 'en' else ZH
    template = table.get(key, ZH.get(key, key))
    return template.format(**values)
