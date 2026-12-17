"""Shared optional UI and Matplotlib theme presets."""
import ast
import math
import pathlib
import pprint
import re
import tempfile

CONFIG_FILE = pathlib.Path(__file__).with_name('themeConfig.py')

BASE_UI = {
    'font': 'Times New Roman',
    'bg': '#f5f7fa', 'surface': '#ffffff', 'text': '#243447',
    'muted': '#5f6b7a', 'accent': '#1976d2', 'border': '#d7dee8',
    'heading': '#e8eef6', 'selected': '#d6e8fb', 'curve': '#1f77b4',
}
BASE_PLOT = {
    'font': 'Times New Roman', 'font_zh': 'Microsoft YaHei',
    'surface': '#ffffff', 'bg': '#fbfcfe',
    'text': '#243447', 'muted': '#5f6b7a', 'edge': '#6b7785',
    'grid': '#d7dee8', 'curve': '#1f77b4', 'line_scale': 1.0,
    'marker_scale': 1.0, 'grid_alpha': 0.55,
}

PRESETS = {
    'academic': {
        'zh': '浅色学术', 'en': 'Light academic',
        'ui': dict(BASE_UI),
        'plot': dict(BASE_PLOT, line_scale=1.15, marker_scale=1.1,
                     grid_alpha=0.45),
    },
    'midnight': {
        'zh': '午夜蓝', 'en': 'Midnight blue',
        'ui': dict(BASE_UI, font='Segoe UI', bg='#172234', surface='#223047',
                   text='#edf3fa', muted='#aebdd0', accent='#6cb6ff',
                   border='#40516b', heading='#2b3c55', selected='#345779',
                   curve='#6cb6ff'),
        'plot': dict(BASE_PLOT, font='DejaVu Sans', surface='#223047',
                     bg='#1b283c', text='#edf3fa', muted='#aebdd0',
                     edge='#8fa2bd', grid='#40516b', curve='#6cb6ff',
                     line_scale=1.2, marker_scale=1.1, grid_alpha=0.35),
    },
    'contrast': {
        'zh': '高对比', 'en': 'High contrast',
        'ui': dict(BASE_UI, font='Segoe UI', bg='#ffffff', surface='#ffffff',
                   text='#101820', muted='#334455', accent='#005fcc',
                   border='#667788', heading='#e4ebf2', selected='#b9d9ff',
                   curve='#005fcc'),
        'plot': dict(BASE_PLOT, font='DejaVu Sans', surface='#ffffff',
                     bg='#ffffff', text='#101820', muted='#334455',
                     edge='#101820', grid='#9aa8b5', curve='#005fcc',
                     line_scale=1.45, marker_scale=1.2, grid_alpha=0.7),
    },
    'soft': {
        'zh': '柔和纸色', 'en': 'Soft paper',
        'ui': dict(BASE_UI, font='Microsoft YaHei UI', bg='#f4f0e8',
                   surface='#fffdf8', text='#3e3a35', muted='#716b62',
                   accent='#8a5a44', border='#d6cbbc', heading='#e9dfd2',
                   selected='#ddc7b6', curve='#8a5a44'),
        'plot': dict(BASE_PLOT, font='DejaVu Sans', surface='#fffdf8',
                     bg='#faf6ef', text='#3e3a35', muted='#716b62',
                     edge='#8a7f72', grid='#d6cbbc', curve='#8a5a44',
                     line_scale=1.05, marker_scale=0.95, grid_alpha=0.4),
    },
    'plain': {
        'zh': '质朴', 'en': 'Plain',
        'ui': dict(BASE_UI),
        'plot': dict(BASE_PLOT),
    },
}


def _plain_variant(zh, en, source):
    plot = dict(source['plot'], font='Times New Roman', line_scale=1.0,
                marker_scale=1.0, grid_alpha=0.55)
    return {'zh': zh, 'en': en, 'ui': dict(source['ui']), 'plot': plot}


PRESETS['plain_dark'] = _plain_variant(
    '质朴深色', 'Plain dark', PRESETS['midnight'])
PRESETS['plain_contrast'] = _plain_variant(
    '质朴高对比', 'Plain high contrast', PRESETS['contrast'])

_DEFAULT_SETTINGS = {'enabled': False, 'preset': 'academic'}
_NUMERIC_PLOT_FIELDS = {'line_scale', 'marker_scale', 'grid_alpha'}


def _copy_theme(theme):
    return {'zh': theme['zh'], 'en': theme['en'],
            'ui': dict(theme['ui']), 'plot': dict(theme['plot'])}


def _normalize_theme(theme):
    """Validate a custom theme and fill omitted UI/plot values from bases."""
    if not isinstance(theme, dict):
        raise ValueError('theme must be a dict')
    if set(theme) - {'zh', 'en', 'ui', 'plot'}:
        raise ValueError('theme contains unknown fields')
    labels = {}
    for language in ('zh', 'en'):
        label = theme.get(language)
        if not isinstance(label, str) or not label.strip():
            raise ValueError('theme zh/en must be non-empty strings')
        labels[language] = label.strip()

    sections = {}
    for name, base in (('ui', BASE_UI), ('plot', BASE_PLOT)):
        values = theme.get(name, {})
        if not isinstance(values, dict) or set(values) - set(base):
            raise ValueError('theme %s contains invalid fields' % name)
        merged = dict(base)
        merged.update(values)
        for field, default in base.items():
            value = merged[field]
            if name == 'plot' and field in _NUMERIC_PLOT_FIELDS:
                if (isinstance(value, bool) or not isinstance(value, (int, float))
                        or (isinstance(value, float) and not math.isfinite(value))):
                    raise ValueError('plot %s must be a finite number' % field)
                if field == 'grid_alpha':
                    if not 0 <= value <= 1:
                        raise ValueError('plot grid_alpha must be between 0 and 1')
                elif value <= 0:
                    raise ValueError('plot %s must be positive' % field)
            elif field == 'font_zh':
                if not isinstance(value, str):
                    raise ValueError('plot font_zh must be a string')
                merged[field] = value.strip()
            elif not isinstance(value, str) or not value.strip():
                raise ValueError('%s %s must be a non-empty string' % (name, field))
            elif field != 'font' and not re.fullmatch(
                    r'#[0-9a-fA-F]{6}', value):
                raise ValueError('%s %s must be a #RRGGBB color' % (name, field))
        sections[name] = merged
    return {'zh': labels['zh'], 'en': labels['en'],
            'ui': sections['ui'], 'plot': sections['plot']}


def _normalize_custom_themes(custom):
    if not isinstance(custom, dict):
        raise ValueError('CUSTOM_THEMES must be a dict')
    normalized = {}
    for key, theme in custom.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError('custom theme keys must be non-empty strings')
        key = key.strip()
        if key in PRESETS or key in normalized:
            raise ValueError('duplicate or built-in custom theme key: %s' % key)
        normalized[key] = _normalize_theme(theme)
    return normalized


def _load_config():
    """Read literal assignments only; never import or execute the config."""
    settings = dict(_DEFAULT_SETTINGS)
    custom = {}
    if not CONFIG_FILE.exists():
        return settings, custom
    try:
        tree = ast.parse(CONFIG_FILE.read_text(encoding='utf-8'))
        values = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name)
                    and target.id in ('THEME', 'CUSTOM_THEMES')
                    for target in node.targets):
                for target in node.targets:
                    if (isinstance(target, ast.Name)
                            and target.id in ('THEME', 'CUSTOM_THEMES')):
                        values[target.id] = ast.literal_eval(node.value)
        custom = _normalize_custom_themes(values.get('CUSTOM_THEMES', {}))
        value = values.get('THEME', {})
        if not isinstance(value, dict):
            raise ValueError('THEME must be a dict')
        enabled = value.get('enabled', False)
        preset = value.get('preset', 'academic')
        if not isinstance(enabled, bool):
            raise ValueError('THEME enabled must be a bool')
        available = dict(PRESETS)
        available.update(custom)
        if not isinstance(preset, str) or preset not in available:
            raise ValueError('THEME preset is unknown')
        settings = {'enabled': enabled, 'preset': preset}
    except (OSError, UnicodeError, SyntaxError, ValueError, TypeError):
        return dict(_DEFAULT_SETTINGS), {}
    return settings, custom


def _write_config(settings, custom):
    """Atomically persist plain Python literals in themeConfig.py."""
    content = ('THEME = %s\n\nCUSTOM_THEMES = %s\n' % (
        pprint.pformat(settings, width=88, sort_dicts=False),
        pprint.pformat(custom, width=88, sort_dicts=False)))
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
                mode='w', encoding='utf-8', dir=CONFIG_FILE.parent,
                prefix='.themeConfig.', suffix='.tmp', delete=False) as stream:
            temporary = pathlib.Path(stream.name)
            stream.write(content)
        temporary.replace(CONFIG_FILE)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def load_settings():
    return _load_config()[0]


def settings():
    return load_settings()


def all_presets():
    """Return independent copies of all built-in and valid custom themes."""
    presets = {key: _copy_theme(theme) for key, theme in PRESETS.items()}
    presets.update(_load_config()[1])
    return presets


def get_preset(key):
    """Return one theme by key, raising KeyError when it does not exist."""
    return all_presets()[key]


def is_builtin(key):
    return isinstance(key, str) and key in PRESETS


def save_settings(settings):
    """Validate and persist THEME without changing CUSTOM_THEMES."""
    if not isinstance(settings, dict):
        raise ValueError('settings must be a dict')
    enabled = settings.get('enabled')
    preset = settings.get('preset')
    if not isinstance(enabled, bool):
        raise ValueError('enabled must be a bool')
    if not isinstance(preset, str) or preset not in all_presets():
        raise ValueError('preset is unknown')
    value = {'enabled': enabled, 'preset': preset}
    custom = _load_config()[1]
    _write_config(value, custom)
    return value


def save_custom_themes(custom):
    """Validate and persist CUSTOM_THEMES, retaining a valid THEME selection."""
    value = _normalize_custom_themes(custom)
    theme_settings, _ = _load_config()
    available = dict(PRESETS)
    available.update(value)
    if theme_settings['preset'] not in available:
        theme_settings = dict(_DEFAULT_SETTINGS)
    _write_config(theme_settings, value)
    return value


def selected_theme():
    setting = load_settings()
    if not setting['enabled']:
        return None
    return get_preset(setting['preset'])


def preset_label(key, language='zh'):
    return get_preset(key)['en' if language == 'en' else 'zh']
