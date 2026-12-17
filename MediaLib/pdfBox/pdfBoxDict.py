"""pdfBoxDict — PDF 工作台的声明配置与界面文案。

核心能力与自测由 pdfBoxCore 提供；本模块只保存 TOOL_INFO、界面文案、
提示、选项与默认值，并做配置自检，不反向依赖 GUI。
自测：python pdfBoxDict.py → PDFBOX_DICT_SELFTEST_OK n
"""
import re

import pdfBoxCore as core

TOOL_INFO = {
    'desc': 'PDF 工作台：预览渲染、范围重组/删除/旋转、文本与图像提取、元数据与加密保存',
    'features': ['页面预览（缩放/翻页/适应窗口），加密 PDF 可凭密码打开',
                 '页码范围 1-3,5,8-：按序提取、删除所选页、旋转另存与多文档合并',
                 '按 DPI 导出 PNG/JPEG 页面图像，提取 UTF-8 文本',
                 '元数据读写、清理压缩另存与 AES-256 加密保存'],
    'requires': ['pymupdf', 'PIL'],
}

TEXT = {
    'title': 'pdfBox — PDF 工作台',
    'panel_title': 'PDF 操作',
    'help_title': 'PDF 工具箱帮助',
    'help': ('PDF 工作台：打开文档后在左侧预览，右侧完成整理与导出。\n\n'
             '1. 打开：支持普通与加密 PDF；加密文档先在「打开密码」中填入'
             '密码再点「打开 PDF…」。所有操作都另存新文件，不会覆盖源文档。\n'
             '2. 页码范围：从 1 开始，空白表示全部页；支持单页 5、闭区间 2-3、'
             '开区间 3- 与 -2，逗号/分号/空格分隔，重复页码自动去重。\n'
             '3. 页面操作：按范围提取为新 PDF；删除所选页另存；对所选页'
             '叠加 90/180/270° 旋转；清理压缩另存；用 AES-256 加密保存。\n'
             '4. 文本与图像：提取所选页文字为 UTF-8 文本；按 DPI 把所选页'
             '渲染为 PNG/JPEG（文件名带页码）。\n'
             '5. 元数据：读取当前文档的标题/作者/主题/关键词，写入时另存副本。\n'
             '6. 合并：多选 PDF 按选择顺序合并；遇到加密文档会提示输入密码。\n'
             '预览缩放选「适应窗口」时随窗口大小自动重排；大页面可滚动查看。'),
    'file_group': ' 文档 ',
    'open': '打开 PDF…',
    'reload': '重新载入',
    'close': '关闭',
    'password': '打开密码',
    'encrypted_yes': '已加密',
    'encrypted_no': '未加密',
    'empty_info': '尚未打开文档。支持加密 PDF（先填打开密码）。',
    'file_line': '{pages} 页 · PDF {version} · {size} · {encrypted}',
    'page': '页码',
    'zoom': '缩放',
    'fit': '适应窗口',
    'pageinfo': '{page}/{pages} 页 · {width:.0f}×{height:.0f} pt · 旋转 {rotation}°',
    'no_page': '打开 PDF 后可在此预览页面。',
    'op_group': ' 页面操作 ',
    'range_label': '页码范围',
    'range_default': '空=全部页',
    'extract': '提取为新 PDF…',
    'delete_rest': '删除所选页另存…',
    'rotate': '旋转',
    'rotate_apply': '旋转并另存…',
    'optimize': '清理压缩另存…',
    'encrypt_password': '加密密码',
    'encrypt': '加密保存…',
    'text_group': ' 文本与图像 ',
    'extract_text': '提取文本…',
    'dpi': 'DPI',
    'format': '格式',
    'export_images': '导出页面图像…',
    'meta_group': ' 元数据 ',
    'meta_title': '标题',
    'meta_author': '作者',
    'meta_subject': '主题',
    'meta_keywords': '关键词',
    'meta_read': '读取',
    'meta_write': '写入并另存…',
    'merge_group': ' 合并 ',
    'merge': '合并 PDF…',
    'output_group': ' 输出 ',
    'status_ready': '就绪：打开 PDF 后可预览、提取、重组与导出。',
    'status_opened': '已打开 {name}：{pages} 页',
    'status_running': '{task}…',
    'done_extract': '已提取 {count} 页：{path}',
    'done_delete': '已删除 {count} 页并另存：{path}',
    'done_rotate': '已旋转 {count} 页并另存：{path}',
    'done_optimize': '已优化另存：{path}（{before} → {after}）',
    'done_encrypt': '已加密另存：{path}',
    'done_text': '已提取文本 {count} 字符：{path}',
    'done_images': '已导出 {count} 张页面图像：{folder}',
    'done_meta': '已写入元数据并另存：{path}',
    'done_meta_read': '已读取当前文档元数据',
    'done_merge': '已合并 {count} 个文档：{pages} 页 → {path}',
    'task_extract': '提取页面',
    'task_delete': '删除页面',
    'task_rotate': '旋转页面',
    'task_optimize': '优化另存',
    'task_encrypt': '加密保存',
    'task_text': '提取文本',
    'task_images': '导出图像',
    'task_meta': '写入元数据',
    'task_merge': '合并文档',
    'failed': '操作失败',
    'open_failed': '打开失败',
    'range_invalid': '页面范围错误',
    'no_doc': '请先打开 PDF 文档。',
    'no_password': '请输入加密密码。',
    'all_pages_deleted': '页码范围不能覆盖全部页面。',
    'busy': '正在执行上一操作，请稍候。',
    'select_pdf': '选择 PDF 文档',
    'select_pdfs': '选择要合并的 PDF（按住 Ctrl 多选）',
    'save_pdf': '另存 PDF',
    'save_text': '保存文本',
    'save_dir': '选择图像输出文件夹',
    'pdf_file': 'PDF 文档',
    'text_file': '文本文件',
    'all_files': '所有文件',
    'password_title': '打开密码 — {name}',
}

TIPS = {
    'password': '受密码保护（加密）的 PDF 在此填写打开密码；普通文档留空。',
    'range': '页码从 1 开始，空白表示全部页。示例：1-3,5,8- 表示第 1–3、5 页和 8 页至末页。',
    'extract': '按页码范围（含输入顺序）提取为新 PDF，适合拆分文档。',
    'delete_rest': '保留页码范围之外的页面并另存。',
    'rotate': '对所选页叠加 90/180/270 度旋转后另存；原文件不变。',
    'optimize': '清理冗余对象、压缩流与图像字体，另存为更小的副本。',
    'encrypt': '用 AES-256 加密整个文档另存；请牢记密码，无法找回。',
    'extract_text': '提取所选页面文字为 UTF-8 文本，空白范围表示全部页。',
    'dpi': '图像渲染分辨率：屏幕预览 96–150，打印约 300，海报可 600。',
    'format': 'PNG 无损适合图表文字，JPEG 体积小适合照片页。',
    'export_images': '把所选页按 DPI 渲染导出，文件名自动附带页码。',
    'meta': '元数据编辑只影响另存副本，源文件保持不变。',
    'merge': '按文件选择顺序合并；加密文档会逐个提示输入密码。',
    'zoom': '「适应窗口」随预览区自动缩放；百分比按页面点尺寸放大。',
}

ZOOM_CHOICES = ('适应窗口', '50%', '75%', '100%', '125%', '150%',
                '200%', '300%')
DPI_CHOICES = ('72', '96', '150', '200', '300', '600')
FORMAT_CHOICES = (('PNG', 'png'), ('JPEG', 'jpg'))
ROTATE_CHOICES = (('90°', 90), ('180°', 180), ('270°', 270))

DEFAULTS = {
    'password': '',
    'range': '',
    'rotate': '90°',
    'encrypt_password': '',
    'dpi': '150',
    'format': 'PNG',
    'zoom': '适应窗口',
}

REQUIRED_TEXT = {
    'title', 'panel_title', 'help_title', 'help', 'file_group', 'open',
    'reload', 'close', 'password', 'empty_info', 'file_line', 'page', 'zoom',
    'fit', 'pageinfo', 'no_page', 'op_group', 'range_label', 'extract',
    'delete_rest', 'rotate', 'rotate_apply', 'optimize', 'encrypt_password',
    'encrypt', 'text_group', 'extract_text', 'dpi', 'format', 'export_images',
    'meta_group', 'meta_title', 'meta_author', 'meta_subject',
    'meta_keywords', 'meta_read', 'meta_write', 'merge_group', 'merge',
    'output_group', 'status_ready', 'status_opened', 'status_running',
    'done_extract', 'done_delete', 'done_rotate', 'done_optimize',
    'done_encrypt', 'done_text', 'done_images', 'done_meta', 'done_merge',
    'done_meta_read',
    'task_extract', 'task_delete', 'task_rotate', 'task_optimize',
    'task_encrypt', 'task_text', 'task_images', 'task_meta', 'task_merge',
    'failed', 'open_failed', 'range_invalid', 'no_doc', 'no_password',
    'all_pages_deleted', 'busy', 'select_pdf', 'select_pdfs', 'save_pdf',
    'save_text', 'save_dir', 'pdf_file', 'text_file', 'all_files',
    'password_title',
}


def validate_config():
    """检查 TOOL_INFO、文案、选项与默认值的一致性。"""
    if not isinstance(TOOL_INFO, dict) or not TOOL_INFO.get('desc'):
        raise AssertionError('TOOL_INFO 缺少 desc')
    if not TOOL_INFO.get('features'):
        raise AssertionError('TOOL_INFO 缺少 features')
    if 'pymupdf' not in TOOL_INFO.get('requires', ()):
        raise AssertionError('TOOL_INFO requires 必须包含 pymupdf')
    missing = REQUIRED_TEXT - set(TEXT)
    if missing:
        raise AssertionError(f'界面文案缺失：{sorted(missing)}')
    for key, tip in TIPS.items():
        if not isinstance(tip, str) or not tip:
            raise AssertionError(f'提示 {key} 不能为空')
    if ZOOM_CHOICES[0] != TEXT['fit']:
        raise AssertionError('缩放首项必须是适应窗口')
    for choice in ZOOM_CHOICES[1:]:
        match = re.fullmatch(r'(\d+)%', choice)
        if not match or not 20 <= int(match.group(1)) <= 800:
            raise AssertionError(f'缩放选项无效：{choice}')
    for choice in DPI_CHOICES:
        if not choice.isdigit() or not 24 <= int(choice) <= 1200:
            raise AssertionError(f'DPI 选项无效：{choice}')
    labels = [label for label, _value in FORMAT_CHOICES]
    values = [value for _label, value in FORMAT_CHOICES]
    if len(set(labels)) != len(labels) or set(values) != set(
            core.IMAGE_FORMATS):
        raise AssertionError('图像格式选项与核心不一致')
    for label, angle in ROTATE_CHOICES:
        if angle not in (90, 180, 270) or label != f'{angle}°':
            raise AssertionError(f'旋转选项无效：{label}')
    expected = {'password', 'range', 'rotate', 'encrypt_password', 'dpi',
                'format', 'zoom'}
    if set(DEFAULTS) != expected:
        raise AssertionError('默认值与控件不一致')
    if DEFAULTS['rotate'] not in dict(ROTATE_CHOICES):
        raise AssertionError('默认旋转角不在选项中')
    if DEFAULTS['format'] not in dict(FORMAT_CHOICES):
        raise AssertionError('默认格式不在选项中')
    if DEFAULTS['dpi'] not in DPI_CHOICES:
        raise AssertionError('默认 DPI 不在选项中')
    if DEFAULTS['zoom'] not in ZOOM_CHOICES:
        raise AssertionError('默认缩放不在选项中')


def _self_test():
    validate_config()
    checks = []

    def check(cond, label):
        if not cond:
            raise AssertionError(label)
        checks.append(label)

    check(REQUIRED_TEXT <= set(TEXT), '必要文案齐全')
    check(all(isinstance(value, str) and value for value in TEXT.values()),
          '文案均为非空字符串')
    check(len(TIPS) == 14, '14 条控件提示')
    check('pymupdf' in TOOL_INFO['requires'], '依赖声明包含 pymupdf')
    check(len(TOOL_INFO['features']) == 4, '四项功能声明')
    check(TEXT['fit'] == ZOOM_CHOICES[0], '缩放首项为适应窗口')
    check(all(re.fullmatch(r'\d+%', choice) for choice in ZOOM_CHOICES[1:]),
          '缩放百分比格式一致')
    check(all(choice.isdigit() for choice in DPI_CHOICES), 'DPI 均为整数')
    check(len(set(DPI_CHOICES)) == len(DPI_CHOICES), 'DPI 选项去重')
    check([angle for _label, angle in ROTATE_CHOICES] == [90, 180, 270],
          '旋转角覆盖三档')
    check({value for _label, value in FORMAT_CHOICES}
          == set(core.IMAGE_FORMATS), '图像格式与核心一致')
    check(set(DEFAULTS) == {'password', 'range', 'rotate', 'encrypt_password',
                            'dpi', 'format', 'zoom'}, '默认值键齐全')
    check(DEFAULTS['rotate'] in dict(ROTATE_CHOICES), '默认旋转有效')
    check(DEFAULTS['format'] in dict(FORMAT_CHOICES), '默认格式有效')
    check(DEFAULTS['dpi'] in DPI_CHOICES, '默认 DPI 有效')
    check(DEFAULTS['zoom'] in ZOOM_CHOICES, '默认缩放有效')
    check(set(DEFAULTS.values()) >= {'', '90°', '150', 'PNG', '适应窗口'},
          '默认值内容符合预期')
    check(TEXT['help'].count('\n') >= 5, '帮助文本分区完整')
    check(all(key in TEXT for key in ('encrypted_yes', 'encrypted_no')),
          '加密状态文案齐全')

    for spec, pages in (('1-3', 3), ('-2', 2), ('2-', 3)):
        check(len(core.parse_pages(spec, 4)) == pages,
              f'页码示例 {spec} 符合核心解析')
    try:
        core.parse_pages('9', 4)
    except ValueError:
        check(True, '核心越界拒绝可用于提示')
    else:
        raise AssertionError('核心越界拒绝可用于提示')

    print(f'PDFBOX_DICT_SELFTEST_OK {len(checks)}')
    return len(checks)


if __name__ == '__main__':
    _self_test()
