"""wordCloudCore — 词云生成核心（文本读取 + jieba 分词/关键词 + WordCloud 布局）。

纯计算模块，不依赖 Tkinter：
- 文本来源：本地文件（自动识别 UTF-8/GB18030/UTF-16 等编码）与网络链接
  （urllib 抓取；HTML 自动去除脚本样式、提取正文并还原实体）
- 分词：jieba 精确/全模式/搜索引擎三种模式，可选 HMM 新词发现、词性过滤、
  最小/最大词长、停用词、用户词典与自定义词；也可先用 jieba.analyse 抽取
  TF-IDF / TextRank 关键词，只保留前 N 个词元
- 蒙版：图片蒙版（近白背景自动吸附）或内置几何形状（圆/椭圆/心形/五角星/
  六边形/圆角矩形/矩形），可选按蒙版明暗着色成品
- 布局：WordCloud 全参数透传（画布/色图/单色/蒙版轮廓/随机种子/重复/
  二元搭配/数字/最短词长等），支持词频布局与文本流布局两种方式
- 导出：PIL 图像、UTF-8-SIG 编码的 CSV 词频表与统计信息

界面在 wordCloudGUI.py，预设与界面文案在 wordCloudDict.py；
本模块不反向导入 Dict 或 GUI，可独立运行自检：python wordCloudCore.py
"""
import csv
import html as html_lib
import math
import os
import pathlib
import re
import tempfile
import time
import urllib.request
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageOps
import jieba
import jieba.analyse as jieba_analyse
import jieba.posseg as pseg
from wordcloud import WordCloud

ENCODINGS = ('utf-8-sig', 'utf-8', 'gb18030', 'utf-16')
MAX_DOWNLOAD = 16 * 1024 * 1024
MASK_WHITE = 250
FONT_CANDIDATES = ('msyh.ttc', 'msyhbd.ttc', 'simhei.ttf', 'simsun.ttc',
                   'Deng.ttf', 'simkai.ttf', 'simfang.ttf', 'SIMYOU.TTF')

_META_CHARSET_RE = re.compile(rb'charset\s*=\s*["\']?([\w-]+)', re.I)
_SCRIPT_RE = re.compile(r'<(script|style|noscript|template|svg)\b.*?</\1>',
                        re.I | re.S)
_COMMENT_RE = re.compile(r'<!--.*?-->', re.S)
_BLOCK_RE = re.compile(
    r'</?(?:p|div|br|li|ul|ol|tr|td|th|table|h[1-6]|section|article|'
    r'header|footer|blockquote|pre)\b[^>]*>', re.I)
_TAG_RE = re.compile(r'<[^>]+>')
_EXTRA_SPLIT_RE = re.compile(r'[\s,，;；、]+')

_USER_DICTS = set()
_EXTRA_WORDS = set()


@dataclass(frozen=True)
class TokenConfig:
    """分词配置；stopwords/extra_words 为不可变集合，便于缓存与线程传递。"""
    mode: str = 'precise'
    hmm: bool = True
    min_len: int = 2
    max_len: int = 0
    drop_numbers: bool = False
    lowercase: bool = False
    pos_keep: tuple = ()
    stopwords: frozenset = field(default_factory=frozenset)
    user_dict: str = ''
    extra_words: tuple = ()
    keyword: str = ''
    topk: int = 100


def font_directory():
    return pathlib.Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'


def resolve_font(path=None):
    """返回可用字体文件的路径；None 时按候选中文字体依次探测，均缺省则用
    WordCloud 自带字体（仅西文）。"""
    if path:
        candidate = pathlib.Path(path)
        if candidate.is_file():
            return str(candidate)
        candidate = font_directory() / path
        if candidate.is_file():
            return str(candidate)
    for name in FONT_CANDIDATES:
        candidate = font_directory() / name
        if candidate.is_file():
            return str(candidate)
    return None


def decode_bytes(raw, charset=None):
    """按指定编码、BOM 与常用编码顺序解码，返回 (文本, 实际编码)。"""
    order = ([charset] if charset else []) + list(ENCODINGS)
    for enc in order:
        try:
            text = raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
        return _normalise(text), enc
    return _normalise(raw.decode('latin-1')), 'latin-1'


def _normalise(text):
    text = text.replace('\ufeff', '')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    return text.strip()


def read_text_file(path):
    """读取本地文本文件，返回 (文本, 编码)。"""
    raw = pathlib.Path(path).read_bytes()
    return decode_bytes(raw)


def _meta_charset(raw):
    match = _META_CHARSET_RE.search(raw[:4096])
    return match.group(1).decode('ascii', 'ignore') if match else None


def _looks_html(text):
    head = text[:1024].lower()
    return any(tag in head for tag in
               ('<!doctype html', '<html', '<body', '<div', '<p>'))


def fetch_url(url, timeout=15, max_bytes=MAX_DOWNLOAD):
    """抓取网络文本；HTML 自动提取正文。返回文本、编码与抓取统计。"""
    request = urllib.request.Request(url, headers={
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                       'bbbroKits-wordCloud/1.0'),
        'Accept': 'text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8',
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(max_bytes)
            content_type = response.headers.get_content_type()
            charset = response.headers.get_content_charset()
            final_url = response.geturl()
            status = response.status
    except Exception as exc:
        raise RuntimeError(f'抓取失败：{exc}') from exc
    if not charset:
        charset = _meta_charset(raw)
    text, encoding = decode_bytes(raw, charset)
    is_html = content_type == 'text/html' or _looks_html(text)
    if is_html:
        text = html_to_text(text)
    return {'text': text, 'encoding': encoding, 'content_type': content_type,
            'html': is_html, 'url': final_url, 'status': status,
            'bytes': len(raw)}


def html_to_text(markup):
    """去除脚本与样式、把块级标签转为换行、剥除标签并还原 HTML 实体。"""
    text = _COMMENT_RE.sub(' ', markup)
    text = _SCRIPT_RE.sub(' ', text)
    text = _BLOCK_RE.sub('\n', text)
    text = _TAG_RE.sub(' ', text)
    text = html_lib.unescape(text)
    text = re.sub(r'[ \t\f\v]+', ' ', text)
    text = re.sub(r'\n\s*\n+', '\n\n', text)
    return text.strip()


def load_stopwords(path=None, extra=None):
    """合并停用词：文件每行一词（# 开头为注释），extra 按空白或逗号分列。"""
    words = set()
    if path:
        text, _ = read_text_file(path)
        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith('#'):
                words.add(line)
    for token in _EXTRA_SPLIT_RE.split(extra or ''):
        if token:
            words.add(token)
    return words


def extract_keywords(text, topk=100, method='tfidf', stopwords=frozenset(),
                     min_len=1, lowercase=False):
    """用 jieba.analyse 抽取前 topk 个 TF-IDF / TextRank 关键词。

    关键词按权重从高到低返回；stopwords 通过临时停用词文件注入抽取器，
    不会污染 jieba.analyse 的全局状态。
    """
    if method not in ('tfidf', 'textrank'):
        raise ValueError("method 必须是 'tfidf' 或 'textrank'")
    topk = max(int(topk), 1)
    extractor = (jieba_analyse.TFIDF() if method == 'tfidf'
                 else jieba_analyse.TextRank())
    if stopwords:
        handle, path = tempfile.mkstemp(suffix='.txt')
        os.close(handle)
        try:
            pathlib.Path(path).write_text(
                '\n'.join(sorted(stopwords)), encoding='utf-8')
            extractor.set_stop_words(path)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
    tags = extractor.extract_tags(text, topK=max(topk * 3, topk + 30))
    stop = set(stopwords)
    result = []
    for word in tags:
        word = word.strip()
        if len(word) < min_len or word in stop:
            continue
        if lowercase:
            word = word.lower()
        result.append(word)
    return result[:topk]


def ensure_jieba(cfg):
    """按需装载用户词典与自定义词，同一词典只装载一次。"""
    if cfg.user_dict:
        path = pathlib.Path(cfg.user_dict)
        if path.is_file() and cfg.user_dict not in _USER_DICTS:
            jieba.load_userdict(str(path))
            _USER_DICTS.add(cfg.user_dict)
    for word in cfg.extra_words:
        if word and word not in _EXTRA_WORDS:
            jieba.add_word(word)
            _EXTRA_WORDS.add(word)


def segment(text, cfg=None):
    """jieba 分词并过滤：标点、停用词、纯数字、词长边界与关键词集合。"""
    cfg = cfg or TokenConfig()
    ensure_jieba(cfg)
    if cfg.pos_keep:
        tokens = [pair.word for pair in pseg.cut(text, HMM=cfg.hmm)
                  if pair.flag[:1] in cfg.pos_keep]
    elif cfg.mode == 'full':
        tokens = jieba.lcut(text, cut_all=True, HMM=cfg.hmm)
    elif cfg.mode == 'search':
        tokens = jieba.lcut_for_search(text, HMM=cfg.hmm)
    else:
        tokens = jieba.lcut(text, cut_all=False, HMM=cfg.hmm)
    stop = cfg.stopwords
    wanted = None
    if cfg.keyword:
        wanted = set(extract_keywords(
            text, cfg.topk, cfg.keyword, stop, cfg.min_len, cfg.lowercase))
    result = []
    for token in tokens:
        word = token.strip()
        if not word or not word.isalnum():
            continue
        if cfg.drop_numbers and word.isdigit():
            continue
        if len(word) < cfg.min_len:
            continue
        if cfg.max_len and len(word) > cfg.max_len:
            continue
        word = word.lower() if cfg.lowercase else word
        if word in stop:
            continue
        if wanted is not None and word not in wanted:
            continue
        result.append(word)
    return result


def word_frequencies(words):
    return Counter(words)


def mask_image(path):
    """把蒙版图像转为灰度图：透明通道先合成到白底（白色为不放置词语区）。"""
    try:
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image)
            if image.mode in ('RGBA', 'LA', 'P'):
                rgba = image.convert('RGBA')
                canvas = Image.new('RGBA', rgba.size, (255, 255, 255, 255))
                image = Image.alpha_composite(canvas, rgba).convert('L')
            else:
                image = image.convert('L')
            return image.copy()
    except OSError as exc:
        raise ValueError(f'无法读取蒙版图像：{path}') from exc


def mask_array(path, invert=False):
    """返回 WordCloud 可用的二维 uint8 蒙版。

    WordCloud 只把精确的 255 视为不可放置区域，因此反相后把接近纯白的
    灰度统一吸附到 255，避免近似白背景（252–254）被误判为可绘制区。
    """
    array = np.asarray(mask_image(path), dtype=np.uint8).copy()
    if invert:
        array = 255 - array
    array[array >= MASK_WHITE] = 255
    return np.ascontiguousarray(array)


def _heart_points(left, top, right, bottom):
    raw = []
    for step in range(240):
        angle = 2 * math.pi * step / 240
        x = 16 * math.sin(angle) ** 3
        y = (13 * math.cos(angle) - 5 * math.cos(2 * angle)
             - 2 * math.cos(3 * angle) - math.cos(4 * angle))
        raw.append((x, y))
    xs = [p[0] for p in raw]
    ys = [p[1] for p in raw]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return [(left + (x - x0) / (x1 - x0) * (right - left),
             top + (y1 - y) / (y1 - y0) * (bottom - top)) for x, y in raw]


def _star_points(cx, cy, radius):
    points = []
    for step in range(10):
        r = radius if step % 2 == 0 else radius * 0.382
        angle = -math.pi / 2 + step * math.pi / 5
        points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return points


def shape_mask(shape, width=1200, height=900, margin=0.04):
    """生成几何蒙版：形状内部 0（可放置词语），外部 255（不可放置）。

    shape 取 circle / ellipse / heart / star / hexagon / rounded / rect，
    尺寸随 width/height 变化，margin 为四周留白比例。
    """
    width, height = max(int(width), 32), max(int(height), 32)
    margin = min(max(float(margin), 0.0), 0.25)
    image = Image.new('L', (width, height), 255)
    draw = ImageDraw.Draw(image)
    pad_x, pad_y = width * margin, height * margin
    left, top = pad_x, pad_y
    right, bottom = width - pad_x, height - pad_y
    cx, cy = width / 2.0, height / 2.0
    if shape == 'rect':
        draw.rectangle([left, top, right, bottom], fill=0)
    elif shape == 'rounded':
        draw.rounded_rectangle([left, top, right, bottom],
                               radius=min(width, height) * 0.12, fill=0)
    elif shape == 'circle':
        radius = min(width, height) * (0.5 - margin)
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                     fill=0)
    elif shape == 'ellipse':
        draw.ellipse([left, top, right, bottom], fill=0)
    elif shape == 'heart':
        draw.polygon(_heart_points(left, top, right, bottom), fill=0)
    elif shape == 'star':
        radius = min(width, height) * (0.5 - margin)
        draw.polygon(_star_points(cx, cy, radius), fill=0)
    elif shape == 'hexagon':
        rx, ry = (right - left) / 2.0, (bottom - top) / 2.0
        draw.polygon([(cx + rx * math.cos(math.radians(angle)),
                       cy + ry * math.sin(math.radians(angle)))
                      for angle in range(0, 360, 60)], fill=0)
    else:
        raise ValueError(f'未知的几何蒙版：{shape}')
    return np.asarray(image, dtype=np.uint8)


def shade_with_mask(image, mask):
    """按蒙版明暗着色成品：白区压暗、深色主体保留（博客后处理同款）。"""
    gray = Image.fromarray(np.asarray(mask, dtype=np.uint8))
    if gray.size != image.size:
        gray = gray.resize(image.size, Image.BILINEAR)
    factor = (255.0 - np.asarray(gray, dtype=np.float32)) / 255.0
    data = np.asarray(image, dtype=np.float32).copy()
    if data.ndim == 3:
        data[..., :3] *= factor[..., None]
    else:
        data *= factor
    return Image.fromarray(np.clip(data, 0, 255).astype(np.uint8),
                           mode=image.mode)


def make_wordcloud(params=None, mask_path=None, invert_mask=False,
                   font_path=None, shape=None):
    """按参数构造 WordCloud 对象；shape 优先于 mask_path。"""
    keyword = dict(params or {})
    if shape:
        mask_data = shape_mask(shape, keyword.get('width', 1200),
                               keyword.get('height', 900))
        if invert_mask:
            mask_data = 255 - mask_data
        keyword['mask'] = mask_data
    elif mask_path:
        keyword['mask'] = mask_array(mask_path, invert_mask)
    else:
        keyword.pop('mask', None)
    font = resolve_font(font_path)
    if font:
        keyword['font_path'] = font
    return WordCloud(**keyword), keyword


def build(text, token_cfg=None, params=None, mask_path=None,
          invert_mask=False, layout_mode='frequencies', font_path=None,
          shape=None, shade=False):
    """完整流程：分词 -> 词频 -> 布局 -> 图像（可选按蒙版着色）。

    layout_mode='frequencies' 用 jieba 词频直接布局（计数精确）；
    layout_mode='text' 把词元以空格拼接交给 WordCloud 自行分词，
    此时 include_numbers / min_word_length / collocations 等文本参数生效。
    """
    if layout_mode not in ('frequencies', 'text'):
        raise ValueError("layout_mode 必须是 'frequencies' 或 'text'")
    token_cfg = token_cfg or TokenConfig()
    t0 = time.perf_counter()
    words = segment(text, token_cfg)
    if not words:
        raise ValueError('分词结果为空：请检查文本来源、停用词与词长设置')
    frequencies = Counter(words)
    wordcloud, used_params = make_wordcloud(
        params, mask_path, invert_mask, font_path, shape)
    layout_t0 = time.perf_counter()
    if layout_mode == 'text':
        wordcloud.generate(' '.join(words))
    else:
        wordcloud.generate_from_frequencies(frequencies)
    layout_seconds = time.perf_counter() - layout_t0
    image = wordcloud.to_image()
    mask_data = used_params.get('mask')
    if shade and mask_data is not None:
        image = shade_with_mask(image, mask_data)
    stats = {
        'chars': len(text),
        'tokens': len(words),
        'unique': len(frequencies),
        'placed': len(wordcloud.words_),
        'width': image.width,
        'height': image.height,
        'layout_mode': layout_mode,
        'elapsed': time.perf_counter() - t0,
        'layout_seconds': layout_seconds,
        'font': wordcloud.font_path,
        'mask': mask_data is not None,
        'mask_kind': ('shape' if shape else
                      'file' if mask_path else 'none'),
        'shade': bool(shade and mask_data is not None),
        'keyword': token_cfg.keyword,
    }
    return {'image': image, 'frequencies': frequencies,
            'params': used_params, 'stats': stats}


def save_image(image, path):
    """保存词云图；JPEG 不支持透明通道时先转 RGB。"""
    path = pathlib.Path(path)
    if path.suffix.lower() in ('.jpg', '.jpeg') and image.mode in ('RGBA', 'LA'):
        image = image.convert('RGB')
    image.save(path)
    return path


def save_frequencies(frequencies, path, limit=None):
    """导出词频 CSV（UTF-8-SIG，便于 Excel 识别中文），返回写出词数。"""
    path = pathlib.Path(path)
    items = Counter(frequencies).most_common(limit)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['词语', '词频'])
        writer.writerows(items)
    return len(items)


def _self_test():
    count = 0

    def check(condition, message):
        nonlocal count
        count += 1
        print(f"[{'OK' if condition else 'FAIL'}] {message}")
        if not condition:
            raise AssertionError(message)

    with tempfile.TemporaryDirectory() as workdir:
        workdir = pathlib.Path(workdir)
        sample = '革命不是请客吃饭，不是做文章。革命是暴动，是一个阶级推翻一个阶级的暴动。'

        gbk_file = workdir / 'gbk.txt'
        gbk_file.write_bytes(sample.encode('gb18030'))
        text, encoding = read_text_file(gbk_file)
        check(text == sample and encoding == 'gb18030', 'GB18030 文本读取与编码识别')

        utf16_file = workdir / 'utf16.txt'
        utf16_file.write_bytes(sample.encode('utf-16'))
        text16, encoding16 = read_text_file(utf16_file)
        check(text16 == sample and encoding16 == 'utf-16', 'UTF-16 文本读取')

        markup = ('<html><head><style>p{color:red}</style></head><body>'
                  '<p>群众是真正的英雄</p><script>var x = 1;</script>'
                  '<p>而&nbsp;我们往往是幼稚可笑的</p></body></html>')
        plain = html_to_text(markup)
        check('群众是真正的英雄' in plain and '幼稚可笑' in plain,
              'HTML 正文提取保留正文')
        check('script' not in plain and 'color:red' not in plain,
              'HTML 提取去除脚本与样式')

        stopwords = load_stopwords(None, '不是, 请客; 暴动')
        check(stopwords == {'不是', '请客', '暴动'}, '停用词按空白与逗号合并')

        cfg = TokenConfig(stopwords=frozenset(stopwords), min_len=2)
        words = segment(sample, cfg)
        check('革命' in words and '不是' not in words and '请客' not in words,
              'jieba 分词与停用词过滤')
        check(len(segment(sample, TokenConfig(mode='full', min_len=1)))
              >= len(words), '全模式切词覆盖精确模式')
        check(all(len(w) >= 2 for w in words), '最短词长过滤')

        frequency = word_frequencies(words)
        check(frequency['革命'] == 2, '词频统计结果正确')

        sample_text = sample * 3
        keywords = extract_keywords(sample_text, topk=3, method='tfidf',
                                    stopwords=frozenset({'不是'}))
        check(len(keywords) == 3, 'TF-IDF 关键词抽取')
        blocked = extract_keywords(sample_text, topk=3, method='tfidf',
                                   stopwords=frozenset({'革命', '暴动', '阶级'}))
        check(not set(blocked) & {'革命', '暴动', '阶级'}, '关键词停用词过滤')
        keyword_cfg = TokenConfig(stopwords=frozenset({'不是'}), min_len=2,
                                  keyword='tfidf', topk=2)
        keyword_words = segment(sample_text, keyword_cfg)
        check(bool(keyword_words) and len(set(keyword_words)) <= 2,
              '关键词模式限制词元集合')

        mask_file = workdir / 'mask.png'
        array = np.full((120, 160), 255, dtype=np.uint8)
        array[20:100, 30:130] = 0
        Image.fromarray(array).save(mask_file)
        loaded = mask_array(mask_file)
        check(loaded.shape == (120, 160) and loaded[0, 0] == 255 and
              loaded[50, 50] == 0, '蒙版灰度化与白色背景判定')
        near_white = workdir / 'near_white.png'
        fuzzy = np.full((60, 80), 252, dtype=np.uint8)
        fuzzy[10:50, 10:70] = 10
        Image.fromarray(fuzzy).save(near_white)
        snapped = mask_array(near_white)
        check(snapped[0, 0] == 255 and snapped[30, 40] == 10,
              '近似白背景吸附到 255')
        inverted = mask_array(mask_file, invert=True)
        check(inverted[0, 0] == 0 and inverted[50, 50] == 255, '蒙版反相')
        circle = shape_mask('circle', 160, 120)
        check(circle.shape == (120, 160) and circle[60, 80] == 0 and
              circle[0, 0] == 255, '几何蒙版圆形内部与角落')
        heart = shape_mask('heart', 160, 120)
        check(heart[60, 80] == 0 and heart[0, 0] == 255, '几何蒙版心形内部与角落')
        white_canvas = Image.new('RGB', (10, 10), 'white')
        half_mask = np.zeros((10, 10), dtype=np.uint8)
        half_mask[:, 5:] = 255
        shaded = np.asarray(shade_with_mask(white_canvas, half_mask))
        check(shaded[5, 2, 0] == 255 and shaded[5, 8, 0] == 0, '蒙版明暗着色')

        font = resolve_font()
        if font:
            cloud_text = '革命 群众 英雄 斗争 中国 革命 群众 英雄 革命 群众 '
            first_word = '革命'
        else:
            cloud_text = ('revolution masses heroes struggle china '
                          'revolution masses heroes revolution masses ')
            first_word = 'revolution'
        params = {'width': 160, 'height': 120, 'scale': 1,
                  'background_color': 'white', 'max_words': 20,
                  'min_font_size': 4, 'max_font_size': 40, 'font_step': 1,
                  'relative_scaling': 0.5, 'prefer_horizontal': 1.0,
                  'margin': 1, 'random_state': 0, 'repeat': True,
                  'colormap': 'Reds'}
        result = build(cloud_text, TokenConfig(min_len=2), params,
                       str(mask_file))
        check(result['image'].size == (160, 120), '词云图像尺寸与蒙版一致')
        check(result['stats']['placed'] >= 3, '词频布局放置词语')
        check(first_word in result['frequencies'], '词频表包含高频词')

        shape_result = build(cloud_text, TokenConfig(min_len=2), dict(params),
                             shape='circle')
        check(shape_result['image'].size == (160, 120) and
              shape_result['stats']['mask_kind'] == 'shape', '几何蒙版生成词云')

        text_result = build(cloud_text, TokenConfig(min_len=2),
                            dict(params), str(mask_file),
                            layout_mode='text')
        check(text_result['stats']['placed'] >= 3, '文本流布局放置词语')

        image_file = workdir / 'out.png'
        save_image(result['image'], image_file)
        with Image.open(image_file) as saved:
            check(saved.size == (160, 120), '词云 PNG 保存与重新打开')

        csv_file = workdir / 'freq.csv'
        save_frequencies({'革命': 9, '群众': 5}, csv_file)
        raw_csv = csv_file.read_bytes()
        check(raw_csv.startswith(b'\xef\xbb\xbf'), '词频 CSV 带 UTF-8 BOM')
        check('革命' in raw_csv.decode('utf-8-sig'), '词频 CSV 内容完整')

        try:
            build('，。；！', TokenConfig(min_len=2))
        except ValueError:
            check(True, '空分词结果给出明确错误')
        else:
            check(False, '空分词结果给出明确错误')

    print(f'WORDCLOUD_SELFTEST_OK {count}')


if __name__ == '__main__':
    _self_test()
