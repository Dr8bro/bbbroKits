# 词云生成工作台（wordCloud / wordCloudGUI）

![wordCloud 界面](../../utils/screenshots/wordCloud.png)

*界面截图：预设「红金剪影」词云：毛泽东选集文本经 jieba 分词后铺入剪影蒙版，右侧显示生成统计与高频词。*

基于 `tkinter + matplotlib + jieba + WordCloud` 的交互式词云工具：从本地文本文件或
网络链接读取语料，用 jieba 分词或 TF-IDF / TextRank 关键词抽取得到词语与权重，
再铺进矩形画布、图片蒙版或内置几何形状（圆形/椭圆/心形/五角星/六边形/圆角矩形/
矩形）。支持 WordCloud 全部常用参数、蒙版反相、按蒙版明暗着色与四套预设方案，
结果可保存为图像并导出词频 CSV。

```
python wordCloudGUI.py     # 图形工作台（默认本地文件来源，预设一键套用）
python wordCloudCore.py    # 核心自检（27 项）
```

核心计算在纯 Python 模块 `wordCloudCore.py`，界面文案、默认参数与预设放在
`wordCloudDict.py`，交互界面在 `wordCloudGUI.py`。三层严格单向依赖：
GUI → Dict/Core，Core 不反向导入 Dict 与 GUI，可独立被脚本复用。

---

## 1. 最小用法（脚本内复用核心）

```python
import wordCloudCore as wcc
import wordCloudDict as cfg

text, encoding = wcc.read_text_file('corpus.txt')      # 返回 (文本, 编码)
token_cfg = wcc.TokenConfig(stopwords=frozenset(cfg.STOPWORDS))
params = {'colormap': 'Reds', 'max_words': 800, 'scale': 2,
          'contour_width': 2, 'contour_color': '#7f1d1d',
          'background_color': '#ffffff', 'random_state': 42}
result = wcc.build(text, token_cfg, params, 'mask.png',
                   layout_mode='frequencies', font_path='msyh.ttc')
wcc.save_image(result['image'], 'wordcloud.png')
wcc.save_frequencies(result['frequencies'], 'freq.csv', limit=200)
print(result['stats'])
```

关键词 + 几何蒙版 + 蒙版着色的组合：

```python
token_cfg = wcc.TokenConfig(keyword='tfidf', topk=100,
                            stopwords=frozenset(cfg.STOPWORDS))
result = wcc.build(text, token_cfg, params, shape='heart', shade=True)
```

`build()` 返回字典：

| 键 | 内容 |
|---|---|
| `image` | `PIL.Image`，尺寸 = 蒙版尺寸（或 width×height）× scale |
| `frequencies` | `Counter`，jieba 词元词频（不受 max_words 截断） |
| `params` | 实际传给 `WordCloud(...)` 的关键字（含解析后的字体与蒙版） |
| `stats` | `chars / tokens / unique / placed / width / height / layout_mode / elapsed / layout_seconds / font / mask / mask_kind / shade / keyword` |

`mask_kind` 取 `'file'`（图片蒙版）、`'shape'`（几何蒙版）或 `'none'`（无蒙版
画布）；`shade` 表示是否执行了蒙版明暗着色；`keyword` 为关键词抽取方式。

注意：`read_text_file` 返回 `(文本, 编码)` 二元组，而 `load_stopwords` 只负责
读取停用词文件与 extra 字串；**内置停用词表在 `wordCloudDict.STOPWORDS`**，需要
过滤虚词时应像上面那样显式合并传入。`TokenConfig.extra_words` 是交给
`jieba.add_word` 的“补充词”，不是删除词。

---

## 2. 文本来源与编码识别

`read_text_file(path)` 读取字节后交给 `decode_bytes(raw, charset=None)`：
优先使用调用方指定编码，然后依次尝试 `utf-8-sig → utf-8 → gb18030 → utf-16`，
全部失败时退回 `latin-1`（保证不抛异常）。解码后统一去掉 BOM、把 `\r\n/\r`
规范为 `\n` 并去除首尾空白。中文老文本常见的 GB18030、带 BOM 的 UTF-8 与
UTF-16 均能自动识别，返回值第二项即实际使用的编码，界面会显示在来源标签里。

`fetch_url(url, timeout=15, max_bytes=16MB)` 用 `urllib` 抓取链接：

- 请求头带桌面浏览器 User-Agent 与 HTML/纯文本 Accept；
- 响应超过 16 MB 的部分直接截断，避免误抓大文件；
- 编码优先取响应头 charset，缺失时用正则从 HTML `<meta>` 前 4 KB 中提取；
- 判定为 HTML（响应类型或开头出现 `<!doctype html>/<html>/<body>` 等）时，
  交给 `html_to_text()` 提取正文——删除注释、`script/style/noscript/template/svg`
  整段，把 `p/div/br/li/tr/h1-6/section/article` 等块级标签替换为换行，剥除
  其余标签，`html.unescape` 还原实体，最后压缩空白与空行；
- 返回 `{'text','encoding','content_type','html','url','status','bytes'}`。

界面默认来源为“本地文件”（启动时路径为空），另有“网络链接”单选；文件来源
缓存键包含文件 `mtime_ns`，同一文件改动后自动重新读取；URL 缓存按链接字符串
保存，重复生成不会反复下载。

---

## 3. jieba 分词、关键词抽取与过滤

`TokenConfig`（frozen dataclass，可安全跨线程传递）字段与含义：

| 字段 | 默认 | 说明 |
|---|---|---|
| `mode` | `'precise'` | `precise` / `full` / `search`，对应 `jieba.lcut`、`lcut(cut_all=True)`、`lcut_for_search` |
| `hmm` | `True` | 隐马尔可夫新词发现，影响未登录词切分 |
| `min_len` | `2` | 最短词长（按字符数），默认过滤单字虚词 |
| `max_len` | `0` | 最长词长，0 为不限 |
| `drop_numbers` | `False` | 丢弃纯数字词元 |
| `lowercase` | `False` | 英文统一转小写后再统计 |
| `pos_keep` | `()` | 词性前缀元组，非空时改用 `jieba.posseg.cut` 并按 `flag[:1]` 过滤（`('n','v')` 或 `'nva'`） |
| `stopwords` | `frozenset()` | 停用词集合，命中即丢弃 |
| `user_dict` | `''` | 用户词典路径，`jieba.load_userdict` 格式，进程内同一词典只加载一次 |
| `extra_words` | `()` | 自定义补充词，逐词 `jieba.add_word`，同样只添加一次 |
| `keyword` | `''` | 关键词抽取方式：`''` 关闭、`'tfidf'`、`'textrank'` |
| `topk` | `100` | 关键词数量；仅 `keyword` 非空时生效 |

`extract_keywords(text, topk=100, method='tfidf', stopwords=frozenset(),
min_len=1, lowercase=False)` 直接调用 `jieba.analyse`：

1. 按 `method` 创建独立的 `TFIDF()` 或 `TextRank()` 抽取器实例，不污染全局；
2. `stopwords` 非空时写入临时文件并 `set_stop_words()`，抽取结束立即删除，
   因此内置停用词同样作用于关键词权重计算；
3. 先按 `max(topk*3, topk+30)` 召回，再按最短词长、停用词与小写化过滤，
   最后截取前 `topk` 个，保证过滤后仍有足够词数。

`segment(text, cfg)` 的过滤顺序：去空白 → 仅保留 `isalnum()` 词元（标点、符号被
丢弃）→ 纯数字过滤 → 最短/最长词长 → 英文小写化 → 停用词过滤 → 关键词集合
过滤（`keyword` 非空时，只保留 `extract_keywords` 返回的词）。关键词模式下
`frequencies` 仍是全文词频计数，因此字号依据稳定、可复现。界面把
`wordCloudDict.STOPWORDS`（约 150 个中文常见虚词与泛化词：的/了/和/是、
我们/他们/自己、一个/这些/什么、进行/可以/必须……）与用户停用词文件合并使用。

停用词文件格式：每行一个词，`#` 开头为注释行。界面“自定义词”输入框支持用
空格、逗号、分号、顿号分隔多个补充词。

---

## 4. 两种布局方式

`build(..., layout_mode=...)` 决定词语如何交给 WordCloud：

| 布局 | 实现 | 特点 |
|---|---|---|
| `frequencies`（词频布局） | `generate_from_frequencies(Counter)` | 严格使用 jieba 计数，词频即字号依据；`include_numbers / min_word_length / collocations / normalize_plurals` 不参与（WordCloud 只在文本分词路径中处理它们） |
| `text`（文本流布局） | `generate(' '.join(words))` | 把已过滤词元以空格拼成一串交给 WordCloud 自行分词统计，上述文本参数与二元搭配生效；词频由 WordCloud 重新估计 |

这也是 GUI 中“内置词长 / 保留数字 / 二元搭配 / 英文复数归一 / 搭配阈值”只在
文本流布局下生效的原因（Dict 的提示文案已注明）。两种布局都受 `max_words /
min_font_size / max_font_size / prefer_horizontal / margin / repeat /
relative_scaling / random_state` 等布局参数控制。

---

## 5. WordCloud 参数覆盖表

GUI 每组控件与 WordCloud 关键字一一对应：

| 分组 | 控件（Dict 键） | WordCloud 参数 | 默认 | 作用 |
|---|---|---|---|---|
| 画布 | 画布宽 `width` / 画布高 `height` | `width` / `height` | 1200×900 | 无蒙版时画布尺寸，几何蒙版也按此生成；图片蒙版被图片尺寸覆盖 |
| 画布 | 放大倍数 `scale` | `scale` | 2 | 最终像素 = 画布/蒙版尺寸 × scale |
| 画布 | 背景色 `background` | `background_color` | `#ffffff` | 背景填充色 |
| 画布 | 颜色模式 `mode` | `mode` | RGB | RGBA 支持透明背景（如 `#ffffff00`） |
| 配色 | 色图 `colormap` | `colormap` | Reds | Matplotlib 全部色图（常用项置顶） |
| 配色 | 单色模式 `single` + 前景色 `single_color` | `color_func` | 关 | 勾选后用固定 RGB 着色，与色图互斥 |
| 配色 | 随机种子 `seed` | `random_state` | 42 | 固定可复现，清空为每次随机 |
| 蒙版 | 蒙版来源 `mask_mode` | — | 蒙版文件 | 在图片蒙版与几何形状间切换 |
| 蒙版 | 蒙版图像 `mask` | `mask` | 空 | 白色不放置词语，灰度塑形 |
| 蒙版 | 蒙版形状 `mask_shape` | `mask`（几何） | 圆形 | 圆形/椭圆/心形/五角星/六边形/圆角矩形/矩形 |
| 蒙版 | 蒙版反相 `invert` | — | 关 | `255 - 灰度`，适配黑底白图 |
| 蒙版 | 按蒙版着色 `shade` | — | 关 | 成品按蒙版明暗压暗（博客同款后处理） |
| 蒙版 | 轮廓宽度 `contour_width` / 轮廓颜色 `contour_color` | 同名参数 | 2 / `#7f1d1d` | 沿蒙版边界画轮廓，0 关闭 |
| 布局 | 最大词数 `max_words` | `max_words` | 600 | 按词频取前 N 个词布局 |
| 布局 | 最小字号 `min_font` | `min_font_size` | 6 | 放不下的词被丢弃 |
| 布局 | 最大字号 `max_font` | `max_font_size` | 0=自动 | 仅 >0 时传递 |
| 布局 | 字号步长 `font_step` | `font_step` | 1 | 搜索字号时的步长 |
| 布局 | 词频缩放 `rel_scaling` | `relative_scaling` | `auto` | 字号与词频关联强度，可 0~1 或 auto |
| 布局 | 横排比例 `prefer_h` | `prefer_horizontal` | 0.9 | 1 全横排，0 全竖排 |
| 布局 | 词间距 `margin` | `margin` | 4 | 词与词最小间距（像素） |
| 布局 | 允许重复 `repeat` | `repeat` | 关 | 同词重复填满画布 |
| 文本流 | 保留数字 `include_numbers` | `include_numbers` | 关 | 仅文本流布局 |
| 文本流 | 内置词长 `min_word_length` | `min_word_length` | 0 | 仅文本流布局 |
| 文本流 | 二元搭配 `collocations` / 搭配阈值 | `collocations` / `collocation_threshold` | 开 / 30 | 仅文本流布局 |
| 文本流 | 英文复数归一 `normalize_plurals` | `normalize_plurals` | 开 | 仅文本流布局 |
| 字体 | 字体 `font` | `font_path` | 微软雅黑 | 见 §8 |

`make_wordcloud(params, mask_path, invert_mask, font_path, shape)` 统一组装：
`shape` 优先于 `mask_path`；几何蒙版直接由 `shape_mask(shape, width, height)`
生成（取 `params` 的宽高）；字体经 `resolve_font` 解析（显式路径 → Windows
字体目录 → 候选列表 → WordCloud 内置西文字体）。

单色模式的 `color_func` 返回 `int` 三元组（0–255）。WordCloud 的 Pillow 渲染
要求颜色为整数，若直接返回 Matplotlib 的 0–1 浮点三元组，Pillow 9+ 会在
`draw_ink` 处抛 `TypeError`；GUI 中先用 `matplotlib.colors.to_rgb` 解析再用
`round(channel * 255)` 转成整数。

---

## 6. 蒙版：图片、几何形状与着色

`mask_image(path)` 把任意图像转为灰度：带透明通道（RGBA/LA/P）的图像先合成到
白底再转灰度，并做 EXIF 方向校正。`mask_array(path, invert)` 生成 WordCloud 所需
二维 `uint8` 数组，关键处理：

1. WordCloud 只把**精确的 255** 视为不可放置区域，而实际素材“白底”往往是
   252–254 的近似白，会漏词到轮廓外。因此数组先把 `>= 250` 的灰度统一吸附为
   255（`MASK_WHITE`），再交给 WordCloud；
2. 勾选“蒙版反相”时先执行 `255 - 灰度` 再吸附，适配黑底白图素材；
3. 中间灰度不会被二元化为黑白，而是参与 WordCloud 的距离变换，形成平滑的边缘
   塑形；因此白底深色剪影可直接使用。

`shape_mask(shape, width=1200, height=900, margin=0.04)` 生成几何蒙版：形状内部
为 0（可放置），外部为 255（不可放置），四周按 `margin` 比例留白，尺寸随画布
宽高变化。支持 7 种形状：

| `shape` | 说明 |
|---|---|
| `circle` | 正圆，半径取短边一半减去留白 |
| `ellipse` | 内接椭圆，铺满画布减留白区域 |
| `heart` | 心形参数方程（16sin³t 等）240 点采样后映射到画布框 |
| `star` | 五角星，外径 = 短边一半减留白，内径 0.382R |
| `hexagon` | 六边形，在留白框内按 60° 顶点绘制 |
| `rounded` | 圆角矩形，圆角半径 = 短边 12% |
| `rect` | 直角矩形，用于纯留白边框效果 |

几何蒙版同样支持“蒙版反相”与轮廓线；`shade_with_mask(image, mask)` 复刻博客的
后处理：`factor = (255 - mask灰度) / 255`，把成品 RGB 乘以该系数——白色背景
（factor=0）压成黑色，深色主体（factor≈1）保留。`build(..., shade=True)` 在
`to_image()` 之后自动执行，前提是存在蒙版（图片或几何）。

界面提供“预览蒙版”弹窗：图片蒙版显示文件名与尺寸，几何蒙版按当前画布宽高
即时生成并显示形状名与尺寸；“清除”按钮只在图片蒙版模式下出现。

---

## 7. 预设方案

`PRESETS` 定义四套组合，界面顶部“预设方案”下拉框选中后点“应用预设”：

| 预设 | 文本 | 蒙版 | 关键参数 |
|---|---|---|---|
| 毛选卷一 · 红金剪影 | 内置 `maoSelectedWorksVol1.txt` | `maoMask.png` | Reds、800 词、最小字号 7、词距 2、轮廓 2px `#7f1d1d`、scale 2 |
| 博客同款 · TF-IDF 剪影 | 内置卷一 | `maoMask.png` | TF-IDF 前 100 关键词、白底 viridis、200 词、楷体、蒙版着色、无轮廓 |
| 心形 · 单色暖红 | 保留当前文本 | 几何心形 | 单色 `#c81d25`、350 词、深红轮廓、白底 |
| 星夜 · 深底亮字 | 保留当前文本 | 几何五角星 | 背景 `#0b1026`、plasma 色图、450 词、灰色轮廓 |

`apply_preset()` 的行为：先恢复 `DEFAULT_VARS`，再套用预设 `vars`；预设声明的
`text` 非空时载入对应内置资源，为空时**保留用户当前选择的文件**；随后设置
蒙版来源、蒙版文件/形状与着色开关。预设不会自动生成，点下拉框时下方提示行会
显示该预设的说明。

“博客同款”对应原博客流程的映射关系：

| 博客步骤 | 本工具实现 |
|---|---|
| `jieba.lcut` 后过滤 `len(word) > 1` | 分词模式“精确模式” + 最短词长 2 |
| `jieba.analyse.extract_tags(text, topK=100)` + `set_stop_words` | 关键词“TF-IDF 关键词” + 关键词数 100，停用词经临时文件注入 |
| `WordCloud(width=800, height=450, background_color='white', font_path=毛体, mask=bg.png)` | 图片蒙版 `maoMask.png`（尺寸由蒙版决定）、白底、楷体、viridis |
| `wordImg[:, :, i] *= np.abs(bgImg - 255) / 255` | 勾选“按蒙版着色”（`shade_with_mask`） |

---

## 8. 字体与中文显示

WordCloud 默认字体不含中文，缺少中文字体会导致方块或空图。核心按候选链
（`msyh.ttc/msyhbd.ttc/simhei.ttf/simsun.ttc/Deng.ttf/simkai.ttf/simfang.ttf/
SIMYOU.TTF/STXIHEI.TTF`）自动探测系统字体；界面字体下拉列出 9 种中文字体
（微软雅黑、微软雅黑粗体、黑体、宋体、楷体、仿宋、等线、幼圆、华文细黑），
也可直接输入字体文件路径或点“…”浏览任意 `.ttf/.ttc/.otf`。自检在无中文字体
的环境中自动改用西文语料，保证跨平台可运行。

> 环境提示：Pillow 9.5.0 在 Python 3.12 上渲染 CJK 字体可能崩溃（段错误）。
> 本项目环境已将 Pillow 固定到 `10.4.0`，既修复该问题又满足 streamlit 的
> `pillow<11` 约束。

## 9. 导出

- `save_image(image, path)`：按扩展名保存 PNG/JPEG/WebP/BMP/TIFF；JPEG 不支持
  透明通道时自动转 RGB。GUI 保存对话框默认文件名 `wordcloud.png`。
- `save_frequencies(frequencies, path, limit=None)`：写 `UTF-8-SIG` 编码 CSV
  （Excel 直接识别中文），表头“词语,词频”，按词频降序，`limit` 可截断前 N 词；
  返回写出词数。注意它接受任意 `dict/Counter`，内部会 `Counter(frequencies)`
  后取 `most_common`。
- 快捷键：`Ctrl+Return` 生成，`Ctrl+S` 保存图片。

## 10. 内置资源与毛选卷一示例

示例资源按类型统一放在 `utils/resources/`：图片在 `imgs/`、文本在 `texts/`（manager 按
`TOOL_INFO.resources` 清单导出时自动 Base64 内嵌）：

| 文件 | 位置 | 说明 |
|---|---|---|
| `maoMask.png` | `utils/resources/imgs/` | 毛泽东剪影蒙版，658×696 灰度素材（演示副本已清理左下角杂点） |
| `maoSelectedWorksVol1.txt` | `utils/resources/texts/` | 《毛泽东选集》第一卷（文章 001–018），约 21.9 万字 / 652,904 字节，UTF-8 |

全四卷原文（约 277 万字节）保留在 `utils/resources/texts/maoSelectedWorksFull.txt`，
仅作存档，不参与扫描、导出与预设。界面不再内置“示例语料”来源，启动即为
“本地文件”来源、空路径、无蒙版图片参数；要体验示例可直接应用第一套预设。

示例词云的前十高频词（内置停用词过滤后）：

革命(606)、中国(537)、红军(523)、矛盾(418)、农民(385)、发展(367)、
帝国主义(290)、战争(281)、敌人(280)、人民(252)。

重新生成示例（工作目录 `MediaLib/wordCloud`）：

```python
import pathlib
import wordCloudCore as wcc
import wordCloudDict as cfg

base = pathlib.Path('../../utils/resources')
text, _ = wcc.read_text_file(base / 'texts' / 'maoSelectedWorksVol1.txt')
tok = wcc.TokenConfig(stopwords=frozenset(cfg.STOPWORDS))
params = {'max_words': 800, 'min_font_size': 7, 'margin': 2,
          'contour_width': 2, 'contour_color': '#7f1d1d',
          'colormap': 'Reds', 'random_state': 42, 'scale': 2,
          'background_color': '#ffffff', 'relative_scaling': 'auto'}
result = wcc.build(text, tok, params, str(base / 'imgs' / 'maoMask.png'),
                   layout_mode='frequencies', font_path='msyh.ttc')
wcc.save_image(result['image'], 'maoWordCloudDemo.png')
wcc.save_frequencies(result['frequencies'],
                     'maoWordCloudDemo_freq.csv', limit=200)
```

实际需求是“任意文本文件/链接 + 任意蒙版（图片或几何形状）”：界面切换来源，
选好蒙版参数后生成即可。

## 11. 程序架构

```
wordCloudCore.py   纯计算：文本读取/抓取、HTML 正文提取、jieba 分词与关键词
   │               抽取、词频统计、图片蒙版处理、几何蒙版生成、WordCloud 组装
   │               与布局、按蒙版着色、图像/CSV 保存
   │               仅依赖 numpy/PIL/jieba/wordcloud，无 Tk
   ▼
wordCloudDict.py   声明：TOOL_INFO（manager 读取）、全部界面文案 TEXT、
   │               SEG_MODES/POS_MODES/KEYWORD_MODES/LAYOUT_MODES/COLOR_MODES/
   │               REL_SCALING/MASK_SOURCES/SHAPE_CHOICES/FONT_CHOICES、
   │               DEFAULT_VARS、PRESETS、STOPWORDS、TIPS
   ▼
wordCloudGUI.py    tkinter/ttk 界面：配置面板 + PlotPane 预览 + InfoBox 输出
                   线程模型：async_call 一次性后台生成，完成后回 UI 线程绘图
```

### 11.1 界面结构

`WordCloudApp` 为 1320×860 主窗口（最小 1120×720），左侧 `PlotPane`
（matplotlib 画布 + 导航工具栏），右侧 408 px 固定列：

1. 标题行 + `HelpButton` 帮助弹窗；
2. `ScrollableFrame` 滚动面板，七组 `LabelFrame`：
   预设方案（下拉 + 应用按钮 + 说明行）、文本来源（本地文件/网络链接）、
   jieba 分词（分词、关键词与过滤）、蒙版与轮廓（来源切换、图片/形状、
   反相/着色、轮廓）、画布与配色、布局与词云参数、生成与导出；
3. 底部 `InfoBox` 显示词元数、唯一词数、放置数、画布尺寸、蒙版类型、用时与
   高频词。

控制栏采用紧凑的双列布局：`_pair()` 把一行拆成两个等宽半框，
`_spin_row/_check_row/_combo_row/_path_row/_color_row` 的标签统一
`label_width=9`（Tk 的宽度单位约为半个汉字，9 格可完整容纳 4 个汉字）。成对行
包括：分词模式/词性过滤、关键词/关键词数、最短/最长词长、过滤纯数字/英文转
小写、画布宽/高、放大倍数/随机种子、背景色/前景色、色图/颜色模式、布局方式/
词频缩放、最大词数/最小字号、最大字号/字号步长、横排比例/词间距、允许重复/
英文复数归一、保留数字/二元搭配、内置词长/搭配阈值、蒙版反相/按蒙版着色、
轮廓宽度/轮廓颜色。

> 布局细节：右侧固定面板先于绘图区 `pack`，保证在高 DPI 或窄窗口下 408 px
> 面板不会被 PlotPane 的请求宽度挤出。

### 11.2 数据流

```
控件事件 → generate()
   │  _collect_source() 校验来源（file 必须存在，url 必须 http(s)）
   │  _token_cfg() 组装 TokenConfig（内置停用词 + 停用词文件 + 关键词模式）
   │  _wc_params() 组装 WordCloud 参数（单色时生成整数 color_func）
   │  _mask_value() 返回 (图片路径, 几何形状)，二者互斥
   │  _set_busy(True) 禁用三个按钮、显示“正在生成词云…”
   ▼
async_call(root, work, _done, _failed)      # 工作线程执行 work
   work: _load_source_text()（带缓存）→ wcc.build(shape=..., shade=...)
   ▼
_done(result)  → _draw()（fig.clear + imshow）→ InfoBox/状态栏
_failed(exc)   → 弹窗 + InfoBox 错误信息，界面恢复可用
```

`async_call` 用 `after(10ms)` 轮询队列，Tk 调用全部留在 UI 线程；21.9 万字的
卷一约 1.7 秒、TF-IDF 关键词模式约 2.3 秒，界面不卡死。

### 11.3 关键取舍

- 核心不感知 Dict/GUI，示例资源路径由 GUI 通过 `resourceKit` 解析，保证单文件
  导出内嵌资源时同样可用；
- 文本缓存区分来源：文件键含 mtime，URL 键为链接本身；
- `TokenConfig` 为冻结 dataclass、停用词为 frozenset，可安全传入工作线程；
- 关键词模式的停用词通过临时文件注入 `jieba.analyse` 实例，用完即删；
- 分词参数非法时（如 `max_font` 非数字）用 `_int/_float` 回退默认值，不中断
  生成；来源与蒙版缺失在 UI 线程提前拦截并给出明确提示。

## 12. 自检与 manager 集成

`python wordCloudCore.py` 运行 27 项断言，覆盖：

1. GB18030 文本读取与编码识别；2. UTF-16 文本读取；3. HTML 正文提取保留正文；
4. HTML 去除脚本与样式；5. 停用词按空白/逗号合并；6. jieba 分词与停用词过滤；
7. 全模式切词覆盖精确模式；8. 最短词长过滤；9. 词频统计正确；
10. TF-IDF 关键词抽取；11. 关键词停用词过滤；12. 关键词模式限制词元集合；
13. 蒙版灰度化与白色背景判定；14. 近白背景（252–254）吸附到 255；
15. 蒙版反相；16. 几何蒙版圆形内部与角落；17. 几何蒙版心形内部与角落；
18. 蒙版明暗着色；19. 词云图像尺寸与蒙版一致；20. 词频布局放置词语；
21. 词频表包含高频词；22. 几何蒙版生成词云；23. 文本流布局放置词语；
24. PNG 保存与重新打开；25. 词频 CSV 带 UTF-8 BOM；26. CSV 内容完整；
27. 空分词结果给出明确错误。成功输出 `WORDCLOUD_SELFTEST_OK 27`。

manager 规范适配（`utils/manager/manager.py` 扫描）：

- 目录 `MediaLib/wordCloud/`，视图 `wordCloudGUI.py` → 基名 `wordCloud`；
- 核心自动识别为 `wordCloudCore.py`，声明文件 `wordCloudDict.py`；
- `TOOL_INFO` 位于 Dict 首个赋值，提供 desc/features/requires，并以 `resources`
  显式声明内嵌资源 `['imgs/maoMask.png', 'texts/maoSelectedWorksVol1.txt']`；
- 视图首部的 `sys.path.insert(...utils/kits)` 行符合 manager 重写规则，
  导出时会被替换为同目录解析；
- 预设文本经 `resourceKit.resource_path('texts', preset['text'])` 载入，蒙版经
  `resourceKit.resource_path('imgs', preset['mask_file'])` 载入；`export_single` 时
  Base64 内嵌、由 `resourceKit` 运行期还原；`export_bundle` 时复制到
  `resources/imgs/maoMask.png` 与 `resources/texts/maoSelectedWorksVol1.txt`；
- 分组 `MediaLib` 已在 `GROUP_INFO` 中登记（中/英描述）。
