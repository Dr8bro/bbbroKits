"""wordCloudDict — 词云工具的声明配置、预设方案、默认参数与界面文案。"""
TOOL_INFO = {
    'desc': '词云生成工作台：文本/链接 + jieba 分词/关键词 + 蒙版 WordCloud',
    'features': ['本地文件（自动识别 UTF-8/GB18030/UTF-16）与网络链接抓取，HTML 自动提取正文',
                 'jieba 精确/全模式/搜索引擎分词与 TF-IDF/TextRank 关键词抽取，停用词与用户词典',
                 '图片蒙版与圆形/椭圆/心形/五角星/六边形等几何蒙版，可选蒙版明暗着色',
                 'WordCloud 全参数与四套预设方案，异步生成，保存图像与 CSV 词频'],
    'requires': ['numpy', 'matplotlib', 'PIL', 'jieba', 'wordcloud'],
    'resources': ['imgs/maoMask.png', 'texts/maoSelectedWorksVol1.txt'],
}

TEXT = {
    'title': 'wordCloud — 词云生成工作台',
    'panel_title': '词云设置',
    'help_title': '词云工具帮助',
    'help': ('词云工坊：把文本切成词，再按词频铺进画布、图片蒙版或几何形状。\n\n'
             '1. 预设方案：内置四套组合（毛选卷一剪影、博客同款 TF-IDF、'
             '心形单色、星夜），选中后点「应用预设」即可一键套用。\n'
             '2. 文本来源：默认读取本地文件（自动识别编码）；网络链接抓取后'
             '自动去除 HTML 标签并提取正文。\n'
             '3. jieba 分词：精确模式用于统计词频，全模式切出所有可能词，'
             '搜索引擎模式补充长词；「关键词抽取」用 TF-IDF 或 TextRank 只保留'
             '前 N 个关键词；停用词文件每行一词，用户词典使用 load_userdict 格式。\n'
             '4. 蒙版：可选图片蒙版（白色区域不放置词语）或几何形状'
             '（圆形/椭圆/心形/五角星/六边形/圆角矩形/矩形，尺寸随画布）；'
             '勾选「按蒙版着色」可按蒙版明暗压暗背景，复刻博客的蒙版后处理。\n'
             '5. 布局：词频布局计数精确；文本流布局把词元交给 WordCloud '
             '再分词，此时「保留数字 / 内置最短词长 / 二元搭配」生效。\n'
             '6. 生成在工作线程执行，界面不阻塞；完成后可保存 PNG/JPEG 等图像，'
             '或导出 UTF-8-SIG 的 CSV 词频表。'),
    'preset_group': ' 预设方案 ',
    'preset': '预设',
    'preset_apply': '应用预设',
    'preset_hint': '选择预设后点「应用预设」；预设会重置参数并载入示例文本/蒙版。',
    'source': ' 文本来源 ',
    'source_file': '本地文件',
    'source_url': '网络链接',
    'browse': '浏览…',
    'segment': ' jieba 分词 ',
    'seg_mode': '分词模式',
    'pos': '词性过滤',
    'keyword': '关键词',
    'topk': '关键词数',
    'hmm': 'HMM 新词发现',
    'min_len': '最短词长',
    'max_len': '最长词长',
    'drop_numbers': '过滤纯数字',
    'lowercase': '英文转小写',
    'stopfile': '停用词表',
    'userdict': '用户词典',
    'extra_words': '自定义词',
    'mask_group': ' 蒙版与轮廓 ',
    'mask_source': '蒙版来源',
    'maskfile': '蒙版图像',
    'mask_shape': '蒙版形状',
    'mask_clear': '清除',
    'invert': '蒙版反相',
    'preview_mask': '预览蒙版',
    'shade': '按蒙版着色',
    'contour_width': '轮廓宽度',
    'contour_color': '轮廓颜色',
    'canvas': ' 画布与配色 ',
    'width': '画布宽',
    'height': '画布高',
    'scale': '放大倍数',
    'background': '背景色',
    'mode': '颜色模式',
    'colormap': '色图',
    'single': '单色模式',
    'single_color': '前景色',
    'seed': '随机种子',
    'layout_group': ' 布局与词云参数 ',
    'layout': '布局方式',
    'font': '字体',
    'max_words': '最大词数',
    'min_font': '最小字号',
    'max_font': '最大字号',
    'font_step': '字号步长',
    'rel_scaling': '词频缩放',
    'prefer_h': '横排比例',
    'margin': '词间距',
    'repeat': '允许词语重复',
    'include_numbers': '保留数字',
    'min_word_length': '内置词长',
    'collocations': '二元搭配',
    'collocation_threshold': '搭配阈值',
    'normalize_plurals': '英文复数归一',
    'actions': ' 生成与导出 ',
    'generate': '生成词云',
    'save_image': '保存图片',
    'save_freq': '导出词频',
    'reset': '恢复默认',
    'info': ' 生成结果 ',
    'ready': '就绪：选择文本与蒙版/形状后点击「生成词云」。',
    'working': '正在生成词云…',
    'done': '生成完成：用时 {elapsed:.2f} s',
    'failed': '生成失败',
    'no_result': '尚无词云结果，请先生成。',
    'saved_image': '已保存图片：{path}',
    'saved_freq': '已导出 {count} 个词：{path}',
    'mask_missing': '请先选择蒙版图像。',
    'preset_missing': '请先在下拉框中选择预设方案。',
    'file_missing': '请选择存在的文本文件。',
    'url_invalid': '请输入 http:// 或 https:// 链接。',
    'font_custom': '浏览字体…',
    'loading': '读取文本…',
}

SEG_MODES = (('精确模式', 'precise'), ('全模式', 'full'),
             ('搜索引擎模式', 'search'))
POS_MODES = (('全部', ''), ('名词', 'n'), ('动词', 'v'), ('形容词', 'a'),
             ('名+动+形', 'nva'))
KEYWORD_MODES = (('关闭', ''), ('TF-IDF 关键词', 'tfidf'),
                 ('TextRank 关键词', 'textrank'))
LAYOUT_MODES = (('词频布局', 'frequencies'), ('文本流布局', 'text'))
COLOR_MODES = ('RGB', 'RGBA')
REL_SCALING = ('auto', '0.0', '0.1', '0.2', '0.3', '0.4', '0.5', '0.6',
               '0.7', '0.8', '0.9', '1.0')
MASK_SOURCES = (('蒙版文件', 'file'), ('几何形状', 'shape'))
SHAPE_CHOICES = (('圆形', 'circle'), ('椭圆', 'ellipse'), ('心形', 'heart'),
                 ('五角星', 'star'), ('六边形', 'hexagon'),
                 ('圆角矩形', 'rounded'), ('矩形', 'rect'))

FONT_CHOICES = (
    ('微软雅黑', 'msyh.ttc'),
    ('微软雅黑粗体', 'msyhbd.ttc'),
    ('黑体', 'simhei.ttf'),
    ('宋体', 'simsun.ttc'),
    ('楷体', 'simkai.ttf'),
    ('仿宋', 'simfang.ttf'),
    ('等线', 'Deng.ttf'),
    ('幼圆', 'SIMYOU.TTF'),
    ('华文细黑', 'STXIHEI.TTF'),
)

DEFAULT_VARS = {
    'seg_mode': '精确模式',
    'pos': '全部',
    'keyword': '关闭',
    'topk': '100',
    'hmm': True,
    'min_len': '2',
    'max_len': '0',
    'drop_numbers': False,
    'lowercase': False,
    'mask_mode': '蒙版文件',
    'mask_shape': '圆形',
    'invert': False,
    'shade': False,
    'contour_width': '2',
    'contour_color': '#7f1d1d',
    'width': '1200',
    'height': '900',
    'scale': '2',
    'background': '#ffffff',
    'mode': 'RGB',
    'colormap': 'Reds',
    'single': False,
    'single_color': '#b91c1c',
    'seed': '42',
    'layout': '词频布局',
    'font': '微软雅黑',
    'max_words': '600',
    'min_font': '6',
    'max_font': '0',
    'font_step': '1',
    'rel_scaling': 'auto',
    'prefer_h': '0.9',
    'margin': '4',
    'repeat': False,
    'include_numbers': False,
    'min_word_length': '0',
    'collocations': True,
    'collocation_threshold': '30',
    'normalize_plurals': True,
    'text_file': '',
    'text_url': '',
    'stopfile': '',
    'userdict': '',
    'extra_words': '',
    'mask': '',
}

# 每套预设重置全部参数后应用；text 为 utils/resources/texts 下的文本名，
# mask_file 为 utils/resources/imgs 下的图片名；空字符串表示保留当前用户选择。
PRESETS = (
    {
        'name': '红金剪影',
        'desc': 'maoMask.png 剪影，Reds 色图、深红轮廓，800 词。',
        'text': 'maoSelectedWorksVol1.txt',
        'mask_mode': '蒙版文件',
        'mask_file': 'maoMask.png',
        'mask_shape': '圆形',
        'shade': False,
        'vars': {
            'colormap': 'Reds', 'max_words': '800', 'min_font': '7',
            'margin': '2', 'contour_width': '2', 'contour_color': '#7f1d1d',
            'scale': '2', 'background': '#ffffff', 'layout': '词频布局',
            'keyword': '关闭', 'single': False,
        },
    },
    {
        'name': 'TF-IDF 剪影',
        'desc': 'TF-IDF 前 100 关键词、白底 viridis、蒙版着色',
        'text': 'maoSelectedWorksVol1.txt',
        'mask_mode': '蒙版文件',
        'mask_file': 'maoMask.png',
        'mask_shape': '圆形',
        'shade': True,
        'vars': {
            'keyword': 'TF-IDF 关键词', 'topk': '100',
            'colormap': 'viridis', 'background': '#ffffff',
            'max_words': '200', 'min_font': '4', 'margin': '2',
            'contour_width': '0', 'scale': '2', 'layout': '词频布局',
            'font': '楷体', 'single': False,
        },
    },
    {
        'name': '心形 · 单色暖红',
        'desc': '几何心形蒙版 + 固定前景色，无需图片素材，使用当前文本。',
        'text': '',
        'mask_mode': '几何形状',
        'mask_file': '',
        'mask_shape': '心形',
        'shade': False,
        'vars': {
            'single': True, 'single_color': '#c81d25',
            'background': '#ffffff', 'max_words': '350', 'min_font': '6',
            'margin': '3', 'contour_width': '2', 'contour_color': '#8b1a1a',
            'scale': '2', 'colormap': 'Reds', 'keyword': '关闭',
        },
    },
    {
        'name': '星夜 · 深底亮字',
        'desc': '五角星几何蒙版 + 深色背景 + plasma 亮色系，适合短文本。',
        'text': '',
        'mask_mode': '几何形状',
        'mask_file': '',
        'mask_shape': '五角星',
        'shade': False,
        'vars': {
            'background': '#0b1026', 'colormap': 'plasma',
            'max_words': '450', 'min_font': '5', 'margin': '2',
            'contour_width': '1', 'contour_color': '#475569',
            'scale': '2', 'keyword': '关闭', 'single': False,
        },
    },
)

# 中文常见虚词与泛化词；单字词同时被默认最短词长过滤，保留以便用户调低词长。
STOPWORDS = frozenset('''
的 了 和 是 就 都 而 及 与 或 也 还 又 很 更 最 太 把 被 让 使 给 向 从 到
于 在 对 为 以 之 其 则 即 却 并 但 但是 然而 不过 因此 所以 因为 由于
如果 虽然 尽管 无论 不论 只要 只有 除非 即使 既然 以及 及其 或者 还是
而且 并且 甚至 至于 关于 对于 按照 根据 通过 经过 随着 作为 成为 为了
以便 以免 除了 只是 就是 也是 都是 不是 不能 不会 不要 不用 没有 还有
一定 一切 一致 一般 一样 一直 一些 一种 一个 两个 三个 任何 所有 每个 各个 各种 这个
那个 这些 那些 这样 那样 这种 那种 这里 那里 这时 那时 这么 那么 怎样
怎么 什么 为什么 如何 多少 几个 人们 大家 自己 我们 你们 他们 她们 它们
咱们 我 你 他 她 它 谁 这 那 哪 个 些 之间 之中 以后 以前 之后 之前
以上 以下 其中 其他 其它 另外 此外 目前 现在 今天 今年 去年 明年 时候
时间 地方 东西 事情 方面 情况 问题 工作 进行 已经 正在 将要 曾经 必须
应该 应当 可以 能够 需要 可能 似乎 好像 大约 十分 非常 比较 更加 最为
特别 尤其 例如 比如 等等 之一 的话 来说 而言 上去 下来 起来 出来 进来
过来 回去 上去 下去 出去
'''.split())

TIPS = {
    'preset': '内置组合方案：选中后点「应用预设」，会重置参数并载入对应示例文本与蒙版。',
    'file': '支持纯文本与 HTML 文件；自动尝试 UTF-8、GB18030、UTF-16 等编码。',
    'url': '抓取 http/https 页面；HTML 会自动去除脚本、样式与标签并还原实体。',
    'seg_mode': '精确模式适合词频统计；全模式切出所有可能词；'
                '搜索引擎模式在精确模式基础上补充长词。',
    'pos': '用 jieba.posseg 按词性前缀过滤；选择后改用精确模式分词。',
    'keyword': '用 jieba.analyse 抽取 TF-IDF 或 TextRank 关键词，'
               '只保留前 N 个词参与词云；与下面的词长/停用词过滤叠加。',
    'topk': '关键词抽取数量；需先在左侧选择抽取方式。',
    'hmm': '启用隐马尔可夫模型发现未登录词；对含生僻组合的文本更友好。',
    'min_len': '按字符数过滤短词；中文默认 2 可去掉单字虚词。',
    'max_len': '按字符数过滤超长词；0 表示不限制。',
    'drop_numbers': '分词阶段丢弃纯数字词元。',
    'lowercase': '把英文词元转小写后再统计，避免大小写拆分词频。',
    'stopfile': '每行一个停用词，# 开头为注释；与内置停用词合并。',
    'userdict': 'jieba 用户词典：词语 [词频] [词性]，每行一条，用于补充专业名词。',
    'extra_words': '临时添加自定义词，多个词用空格或逗号分隔（jieba.add_word）。',
    'mask_source': '在图片蒙版与内置几何形状之间切换；几何形状按画布宽高生成。',
    'maskfile': 'PNG/JPG 均可；白色区域不放置词语，其余灰度塑形'
                '（透明通道先合成白底）。',
    'mask_shape': '几何蒙版随画布宽高生成：圆形/椭圆/心形/五角星/六边形/'
                  '圆角矩形/矩形，内部铺词、外部留白。',
    'invert': '适配黑底白图素材：勾选后按 255 - 灰度 反转蒙版。',
    'shade': '复刻博客后处理：按蒙版明暗给成品着色，白色区域压暗、'
             '深色主体保留，适合剪影类蒙版。',
    'contour_width': '沿蒙版边界绘制轮廓线的宽度，0 表示不绘制。',
    'contour_color': '轮廓线颜色；仅在设置蒙版与轮廓宽度后可见。',
    'width': '画布宽度（像素）；文件蒙版由图片尺寸决定，几何蒙版按此尺寸生成。',
    'height': '画布高度（像素）；文件蒙版由图片尺寸决定，几何蒙版按此尺寸生成。',
    'scale': '渲染放大倍数：最终图像为画布/蒙版尺寸乘以该值，提升清晰度。',
    'background': '背景颜色；RGBA 模式下配合透明背景（如 #ffffff00）使用。',
    'mode': 'RGB 为不透明图像；RGBA 支持透明背景。',
    'colormap': '按词频映射的 Matplotlib 色图；与单色模式互斥。',
    'single': '所有词使用同一前景色（WordCloud color_func）。',
    'seed': '随机种子：固定值可复现布局；每次变化可获得不同排布。',
    'layout': '词频布局用 jieba 词频直接布局；文本流布局把词元交给 WordCloud '
              '再分词，保留数字、内置最短词长与二元搭配等文本参数生效。',
    'font': '选择中文字体文件；列表外可输入字体路径或点「浏览字体…」。',
    'max_words': '参与布局的最大词数（按词频从高到低）。',
    'min_font': '最小字号；过小会放置更多词但难以辨认。',
    'max_font': '最大字号；0 表示由画布与词频自动决定。',
    'font_step': '字号搜索步长；大于 1 可加快布局但字号选择更粗。',
    'rel_scaling': '词频与字号的相对缩放：auto 或 0~1；越大字号差异越明显。',
    'prefer_h': '横向排列概率；1 表示全部横排，0 表示全部竖排。',
    'margin': '词与词之间的间距（像素）。',
    'repeat': '允许同一词语重复出现以填满画布。',
    'include_numbers': '文本流布局时保留数字词元。',
    'min_word_length': '文本流布局时 WordCloud 内置分词的最短词长。',
    'collocations': '文本流布局时统计二元搭配并作为整体词绘制。',
    'collocation_threshold': '二元搭配被接受的最小共现次数阈值。',
    'normalize_plurals': '文本流布局时把英文复数归一为单数。',
}
