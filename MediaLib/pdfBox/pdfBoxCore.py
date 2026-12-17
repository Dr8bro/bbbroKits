"""pdfBoxCore — PDF 工作台核心（纯逻辑，无 Tk 依赖，配套 pdfBoxGUI.py）。

基于 PyMuPDF：打开与密码认证、预览渲染、页面范围解析、按序重组/删除/
旋转/插入/合并、文本提取、按 DPI 导出页面图像、元数据读写、清理压缩
另存与 AES-256 加密保存。GUI 只负责取参数与显示，文件操作集中在本模块；
工作线程应各自重新打开文档，避免共享 PyMuPDF 对象。

自测：python pdfBoxCore.py → PDFBOX_SELFTEST_OK n
"""
import pathlib
import re

import pymupdf
from PIL import Image

ZOOM_MIN, ZOOM_MAX = 0.05, 8.0
IMAGE_FORMATS = {'png': 'PNG', 'jpg': 'JPEG'}
METADATA_KEYS = ('title', 'author', 'subject', 'keywords', 'creator',
                 'producer')


def human_size(size):
    """字节数转可读文本。"""
    size = float(size)
    if size < 1024:
        return f'{int(size)} B'
    for unit in ('KB', 'MB', 'GB', 'TB'):
        size /= 1024
        if size < 1024 or unit == 'TB':
            return f'{size:.1f} {unit}'


def parse_pages(spec, count):
    """把 '1-3,5,8-' 解析为 0 基页索引列表（保持顺序、去重）。

    空字符串表示全部页面；支持单页 n、闭区间 a-b、开区间 a- 与 -b，
    页码按用户习惯从 1 开始。越界或格式错误抛出 ValueError。
    """
    if count < 1:
        raise ValueError('文档没有页面')
    text = str(spec or '').strip()
    if not text:
        return list(range(count))
    tokens = [token for token in re.split(r'[,，;；\s]+', text) if token]
    if not tokens:
        raise ValueError(f'页面范围无效：{spec}')
    picked, seen = [], set()
    for token in tokens:
        match = re.fullmatch(r'(\d*)\s*-\s*(\d*)|(\d+)', token)
        if not match:
            raise ValueError(f'页面范围无效：{token}')
        if match.group(3):
            start = end = int(match.group(3))
        else:
            start = int(match.group(1)) if match.group(1) else 1
            end = int(match.group(2)) if match.group(2) else count
        if start < 1 or end > count or start > end:
            raise ValueError(
                f'页码越界或区间倒置：{token}（合法范围 1–{count}）')
        for number in range(start, end + 1):
            if number - 1 not in seen:
                seen.add(number - 1)
                picked.append(number - 1)
    return picked


def get_metadata(doc):
    """读取元数据，缺失字段补空串。"""
    values = dict(doc.metadata or {})
    return {key: values.get(key) or '' for key in METADATA_KEYS}


def set_metadata(doc, values):
    """写入元数据；未提供的字段保留原值。"""
    merged = {key: (doc.metadata or {}).get(key) or ''
              for key in METADATA_KEYS}
    for key in METADATA_KEYS:
        if key in values:
            merged[key] = str(values[key])
    doc.set_metadata(merged)
    return get_metadata(doc)


def document_info(doc, path=None):
    """收集文件名、页数、版本、加密状态、文件大小与元数据。"""
    path = pathlib.Path(path) if path else None
    try:
        version = str((doc.metadata or {}).get('format') or '')
    except Exception:
        version = ''
    version = version.replace('PDF', '').strip()
    return {
        'name': path.name if path else (doc.name or '未命名'),
        'path': str(path) if path else '',
        'pages': doc.page_count,
        'encrypted': bool(doc.needs_pass or doc.is_encrypted),
        'version': version,
        'size': path.stat().st_size if path and path.is_file() else 0,
        'metadata': get_metadata(doc),
    }


def open_document(path, password=None):
    """打开 PDF 并返回 (document, info)；加密文档需要正确密码。"""
    path = pathlib.Path(path)
    if not path.is_file():
        raise ValueError(f'文件不存在：{path}')
    try:
        doc = pymupdf.open(str(path))
    except Exception as exc:
        raise ValueError(f'无法以 PDF 打开：{exc}') from exc
    try:
        if doc.needs_pass:
            if not password:
                raise ValueError('文档已加密，请输入打开密码')
            if not doc.authenticate(password):
                raise ValueError('打开密码错误')
        info = document_info(doc, path)
    except Exception:
        doc.close()
        raise
    return doc, info


def page_size(doc, index):
    """页面显示尺寸（点，已含旋转）。"""
    if not 0 <= index < doc.page_count:
        raise ValueError(f'页码越界：{index + 1}/{doc.page_count}')
    rect = doc[index].rect
    return rect.width, rect.height


def page_rotation(doc, index):
    """页面旋转角度（0/90/180/270）。"""
    return int(doc[index].rotation) % 360


def render_page(doc, index, zoom=1.0):
    """把第 index 页渲染为 RGB PIL 图像；zoom 相对 72 DPI。"""
    if not 0 <= index < doc.page_count:
        raise ValueError(f'页码越界：{index + 1}/{doc.page_count}')
    zoom = min(max(float(zoom), ZOOM_MIN), ZOOM_MAX)
    pix = doc[index].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom),
                                alpha=False)
    return Image.frombytes('RGB', (pix.width, pix.height), pix.samples)


def extract_text(doc, pages, out_path, separator='\n\n'):
    """把所选页文本写入 UTF-8 文件，返回 (路径, 字符数)。"""
    pages = list(pages)
    if not pages:
        raise ValueError('未选择任何页面')
    parts = []
    for index in pages:
        text = doc[index].get_text().strip()
        if text:
            parts.append(text)
    text = separator.join(parts)
    out_path = pathlib.Path(out_path)
    out_path.write_text(text + ('\n' if text else ''), encoding='utf-8')
    return out_path, len(text)


def save_pdf(doc, out_path, password=None, owner_password=None):
    """清理压缩后另存；password 非空时用 AES-256 加密。"""
    out_path = pathlib.Path(out_path)
    kwargs = {'garbage': 4, 'deflate': True, 'deflate_images': True,
              'deflate_fonts': True}
    if password:
        kwargs.update(encryption=pymupdf.PDF_ENCRYPT_AES_256,
                      user_pw=str(password),
                      owner_pw=str(owner_password or password))
    doc.save(str(out_path), **kwargs)
    return out_path


def build_pdf(src, pages, out_path=None, rotate=None):
    """按 pages 顺序复制页面生成新文档，可叠加相对旋转。

    rotate 为 {源页索引: 角度}；out_path 为 None 时返回内存文档，
    否则另存后返回路径。
    """
    pages = list(pages)
    if not pages:
        raise ValueError('未选择任何页面')
    out = pymupdf.open()
    for index in pages:
        out.insert_pdf(src, from_page=index, to_page=index)
        angle = int((rotate or {}).get(index, 0)) % 360
        if angle:
            page = out[out.page_count - 1]
            page.set_rotation((page.rotation + angle) % 360)
    if out_path is None:
        return out
    save_pdf(out, out_path)
    out.close()
    return pathlib.Path(out_path)


def insert_pages(base, src, pages, position):
    """把 src 的指定页插入 base 的 position 之前，返回内存文档。"""
    pages = list(pages)
    if not pages:
        raise ValueError('未选择任何页面')
    if not 0 <= position <= base.page_count:
        raise ValueError(f'插入位置越界：{position}（共 {base.page_count} 页）')
    out = pymupdf.open()
    if position:
        out.insert_pdf(base, from_page=0, to_page=position - 1)
    for index in pages:
        out.insert_pdf(src, from_page=index, to_page=index)
    if position < base.page_count:
        out.insert_pdf(base, from_page=position, to_page=base.page_count - 1)
    return out


def merge_pdfs(entries, out_path):
    """按顺序合并 PDF；entries 元素为路径或 (路径, 密码)。"""
    out = pymupdf.open()
    try:
        for entry in entries:
            path, password = entry if isinstance(entry, tuple) else (entry, None)
            doc, _info = open_document(path, password)
            try:
                out.insert_pdf(doc)
            finally:
                doc.close()
        if not out.page_count:
            raise ValueError('没有可合并的页面')
        save_pdf(out, out_path)
    finally:
        out.close()
    return pathlib.Path(out_path)


def export_pages(doc, pages, out_dir, dpi=150, image_format='png',
                 quality=90):
    """按 DPI 导出页面图像，文件名 <文档名>_p0001.png，返回路径列表。"""
    image_format = str(image_format).lower()
    if image_format not in IMAGE_FORMATS:
        raise ValueError(f'不支持的图像格式：{image_format}')
    pages = list(pages)
    if not pages:
        raise ValueError('未选择任何页面')
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zoom = float(dpi) / 72.0
    stem = pathlib.Path(doc.name).stem or 'page'
    written = []
    for index in pages:
        image = render_page(doc, index, zoom)
        target = out_dir / f'{stem}_p{index + 1:04d}.{image_format}'
        if image_format == 'jpg':
            image.save(target, IMAGE_FORMATS[image_format], quality=quality)
        else:
            image.save(target, IMAGE_FORMATS[image_format])
        written.append(target)
    return written


def optimize_copy(path, out_path, password=None):
    """清理冗余对象并压缩后另存，返回 (原字节, 新字节)。"""
    doc, info = open_document(path, password)
    try:
        save_pdf(doc, out_path)
    finally:
        doc.close()
    return info['size'], pathlib.Path(out_path).stat().st_size


def _make_fixture(path, pages=4):
    """自测样例：带文字与元数据的多页 PDF。"""
    doc = pymupdf.open()
    for index in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 96), f'pdfBox page {index + 1}', fontsize=24)
        page.insert_text((72, 132), 'hello pdf', fontsize=12)
    doc.set_metadata({'title': 'pdfBox fixture', 'author': 'bbbroKits',
                      'subject': 'self test', 'keywords': 'pdf,test',
                      'creator': 'pdfBoxCore', 'producer': 'PyMuPDF'})
    doc.save(str(path))
    doc.close()
    return pathlib.Path(path)


def _self_test():
    import tempfile

    total = 0

    def check(cond, label):
        nonlocal total
        if not cond:
            raise AssertionError(label)
        total += 1
        print(f'  OK {label}')

    def rejects(fn, label, needle=None):
        nonlocal total
        try:
            fn()
        except ValueError as exc:
            if needle is not None and needle not in str(exc):
                raise AssertionError(f'{label}：错误信息缺少「{needle}」')
            total += 1
            print(f'  OK {label}')
        else:
            raise AssertionError(label)

    with tempfile.TemporaryDirectory(prefix='pdfbox_',
                                     ignore_cleanup_errors=True) as tmp:
        tmp = pathlib.Path(tmp)
        src_path = _make_fixture(tmp / 'fixture.pdf')

        check(parse_pages('', 4) == [0, 1, 2, 3], '空范围表示全部页面')
        check(parse_pages('1,3', 4) == [0, 2], '单页与逗号分隔')
        check(parse_pages('2-3', 4) == [1, 2], '闭区间')
        check(parse_pages('3-', 4) == [2, 3], '开区间到尾页')
        check(parse_pages('-2', 4) == [0, 1], '开区间从首页起')
        check(parse_pages('3,1,3', 4) == [2, 0], '去重且保持顺序')
        check(parse_pages('1，2；3', 4) == [0, 1, 2], '中文分隔符')
        rejects(lambda: parse_pages('0', 4), '页码 0 被拒绝')
        rejects(lambda: parse_pages('5', 4), '越界页码被拒绝')
        rejects(lambda: parse_pages('3-2', 4), '倒置区间被拒绝')
        rejects(lambda: parse_pages('a', 4), '非数字范围被拒绝')
        rejects(lambda: parse_pages('1--2', 4), '双横线范围被拒绝')

        doc, info = open_document(src_path)
        check(info['pages'] == 4 and info['name'] == 'fixture.pdf',
              '打开文档并统计页数')
        check(not info['encrypted'] and info['size'] > 0,
              '未加密且文件大小有效')
        check(info['version'].startswith('1.'), '读取 PDF 版本')
        check(get_metadata(doc)['title'] == 'pdfBox fixture', '读取元数据标题')
        rejects(lambda: open_document(tmp / 'missing.pdf'),
                '缺失文件给出明确错误', '文件不存在')

        text_path = tmp / 'out.txt'
        _out, count = extract_text(doc, [0, 3], text_path)
        text = text_path.read_text(encoding='utf-8')
        check(count > 0 and 'pdfBox page 1' in text
              and 'pdfBox page 4' in text, '提取所选页文本')

        image = render_page(doc, 0, 1.0)
        check(abs(image.width - 595) <= 1 and abs(image.height - 842) <= 1,
              '渲染尺寸约等于页面点尺寸')
        check(abs(render_page(doc, 0, 0.5).width - 297) <= 1,
              '缩放渲染尺寸减半')
        rejects(lambda: render_page(doc, 9), '渲染越界页码被拒绝')
        width, height = page_size(doc, 0)
        check(abs(width - 595) <= 1 and abs(height - 842) <= 1,
              '页面尺寸（点）')

        reversed_path = tmp / 'reversed.pdf'
        build_pdf(doc, [3, 2, 1, 0], reversed_path)
        rev, rev_info = open_document(reversed_path)
        check(rev_info['pages'] == 4 and 'page 4' in rev[0].get_text()
              and 'page 1' in rev[3].get_text(), '页面按指定顺序重组')
        rev.close()

        subset_path = tmp / 'subset.pdf'
        build_pdf(doc, parse_pages('2-3', 4), subset_path, rotate={1: 90})
        sub, sub_info = open_document(subset_path)
        check(sub_info['pages'] == 2 and sub[0].get_text().find('page 2') >= 0
              and sub[0].rotation == 90, '提取页面并叠加旋转')
        sub.close()

        deleted_path = tmp / 'deleted.pdf'
        build_pdf(doc, [index for index in range(4) if index not in (1, 2)],
                  deleted_path)
        deleted, deleted_info = open_document(deleted_path)
        check(deleted_info['pages'] == 2
              and 'page 1' in deleted[0].get_text()
              and 'page 4' in deleted[1].get_text(), '删除所选页后另存')
        deleted.close()

        merged_path = tmp / 'merged.pdf'
        merge_pdfs([src_path, src_path], merged_path)
        merged, merged_info = open_document(merged_path)
        check(merged_info['pages'] == 8, '按顺序合并两个 PDF')
        merged.close()

        second_path = _make_fixture(tmp / 'second.pdf', pages=1)
        second, _ = open_document(second_path)
        combined = insert_pages(doc, second, [0], 1)
        check(combined.page_count == 5
              and 'page 1' in combined[0].get_text()
              and 'page 1' in combined[1].get_text()
              and 'page 2' in combined[2].get_text(), '插入他页到指定位置')
        combined.close()
        second.close()
        rejects(lambda: insert_pages(doc, doc, [0], 9), '插入位置越界被拒绝')

        images = export_pages(doc, [0, 2], tmp / 'img', dpi=144,
                              image_format='png')
        check(len(images) == 2 and all(path.is_file() for path in images),
              '导出所选页为 PNG')
        with Image.open(images[0]) as rendered:
            check(abs(rendered.width - 1190) <= 1, 'PNG 分辨率随 DPI 缩放')
        jpgs = export_pages(doc, [0], tmp / 'jpg', dpi=96,
                            image_format='jpg')
        check(jpgs[0].suffix == '.jpg' and jpgs[0].stat().st_size > 0,
              '导出 JPEG')
        rejects(lambda: export_pages(doc, [0], tmp / 'bad', image_format='gif'),
                '不支持的图像格式被拒绝')

        meta_doc = pymupdf.open(str(src_path))
        set_metadata(meta_doc, {'title': '重命名标题', 'author': 'tester'})
        meta_path = tmp / 'meta.pdf'
        save_pdf(meta_doc, meta_path)
        meta_doc.close()
        meta, _ = open_document(meta_path)
        values = get_metadata(meta)
        check(values['title'] == '重命名标题' and values['author'] == 'tester'
              and values['subject'] == 'self test',
              '写入元数据并保留其他字段')
        meta.close()

        enc_path = tmp / 'encrypted.pdf'
        enc_doc = pymupdf.open(str(src_path))
        save_pdf(enc_doc, enc_path, password='secret')
        enc_doc.close()
        rejects(lambda: open_document(enc_path),
                '加密文档缺少密码被拒绝', '密码')
        rejects(lambda: open_document(enc_path, 'wrong'),
                '错误密码被拒绝', '密码')
        enc, enc_info = open_document(enc_path, 'secret')
        check(enc_info['encrypted'] and enc_info['pages'] == 4,
              '正确密码可打开加密文档')
        enc.close()

        opt_path = tmp / 'optimized.pdf'
        before, after = optimize_copy(src_path, opt_path)
        check(before > 0 and after > 0 and opt_path.is_file(),
              '优化另存输出有效')
        opt, opt_info = open_document(opt_path)
        check(opt_info['pages'] == 4, '优化另存可正常打开')
        opt.close()

        check(human_size(0) == '0 B' and human_size(1536) == '1.5 KB'
              and human_size(5 * 1024 * 1024) == '5.0 MB', '可读文件大小')
        doc.close()

        check(_make_fixture(tmp / 'again.pdf', pages=2).is_file(),
              '样例构建可重复调用')
        again, again_info = open_document(tmp / 'again.pdf')
        check(again_info['pages'] == 2, '样例页数可配置')
        again.close()

    print(f'PDFBOX_SELFTEST_OK {total}')
    return total


if __name__ == '__main__':
    _self_test()
