# codecBox — 左右格式转换工作台

![codecBox 界面](../../utils/screenshots/codecBox.png)

*界面截图：结构化数据组 JSON → YAML 示例转换，左侧输入、右侧结果同步显示编码与大小。*

基于 `tkinter + ttk` 的左右对照格式转换工作台：左侧输入、右侧输出，同一功能组
内的文本/结构化/字节格式可同层互转，压缩解压与加密解密按方向 ⏭ / ⏮ 执行。
全部算法基于 Python 标准库，核心、业务流程与界面分离；耗时任务在后台线程运行
并可中断，大文件只在两侧显示路径与元数据。

## 运行与自测

```bash
python Tools/codecBox/codecBoxGUI.py
python Tools/codecBox/codecBox.py     # CODECBOX_SELFTEST_OK 95
                                      # CODECBOX_TRANSFORM_SELFTEST_OK 22
                                      # CODECBOX_JOB_SELFTEST_OK
```

- `codecEngine` 与 `codecTransform` 自测覆盖全部格式与算法往返；`_job_self_test`
  覆盖中文/emoji 文本、文件级编解码、导出、同文件保护、取消与临时文件清理。
- 必需依赖：无（仅标准库）。AES-256-GCM / AES-128-GCM / ChaCha20-Poly1305 / Fernet
  需要 `cryptography`，未安装时 `algorithm_available(key)` 返回 False、对应算法不可用；
  XOR 仅用于教学演示。

## 界面与工作模式

| 模式 | 行为 |
|---|---|
| 静态模式 | 点击 ⏭（左→右）或 ⏮（右→左）手动转换 |
| 自动刷新 | 格式、算法、参数或文本变化后，以另一侧数据为源自动重算 |
| 自动示例 | 切换格式或算法时自动填入对应示例（方向性算法同时填入示例密码/密钥） |

- 顶部配置行：模式、功能组/算法组、子组或具体算法、运行状态与「中断」按钮。
- 左右各一个 `EditorPane`：标题栏含格式/算法下拉、参数区与
  「示例 / 导入 / 导出 / 复制 / 清空」按钮，正文为可换行文本或大文件信息。
- 底部显示两侧编码、字节数摘要与状态消息；`HelpButton` 提供使用说明。
- 关闭窗口时取消在跑任务、清理全部临时结果文件。

## 同层格式互转（3 功能组 / 25 格式）

`run_format(source_key, target_key, source)` 只允许同一功能组内转换，跨组会报
「不允许跨功能组转换」。结构化数据内部以 JSON 为中转统一解析与编码。

| 功能组 | 格式（`FORMATS`） |
|---|---|
| 文本与转义（`text`，7） | 文本、Unicode 转义、URL 百分号编码、HTML 实体、XML 实体、IDNA/Punycode、ROT13 |
| 结构化数据（`structured`，9） | JSON、YAML、TOML、CSV、INI、Plist、URL 查询字符串、JSON Lines、Python 字面量 |
| 字节表示（`bytes`，9） | Hex、Base64、Base64URL、Base32、Ascii85、Base16、Quoted-Printable、二进制转储、二进制位 |

`codecEngine.py` 底层定义 7 个操作组（字符编码、文本转义、字节编码与加密、结构化
数据、压缩与封装、二进制工具、标准库工具）共 95 个可逆操作，格式转换即
「解析为中间值 → 编码为目标格式」的组合；另含 MD5/SHA/HMAC、struct 打包、
ZIP/TAR 等操作供脚本直接复用。

## 压缩与加密（2 方向组 / 11 算法）

方向性算法由 `codecTransform.py` 声明，输出编码可选 `base64` 或 `hex`。

| 方向组 | 子组 | 算法 | 主要参数 |
|---|---|---|---|
| 压缩与解压（`compression`） | 流式压缩 | Zlib、Gzip、BZ2、LZMA | 压缩级别 0–9（LZMA 为预设 0–9） |
| | 归档封装 | ZIP、TAR | 归档文件名 |
| 加密与解密（`encryption`） | 现代对称加密 | AES-256-GCM、AES-128-GCM、ChaCha20-Poly1305 | 密码、密钥派生（PBKDF2 / Scrypt）、PBKDF2 迭代、Scrypt N |
| | 密码封装 | Fernet | 同上 |
| | 经典与教学 | XOR（教学） | 密钥 |

- 加密使用随机 salt/nonce，输出带算法标识的自描述信封；解密按信封恢复参数。
- `export_pane()` 负责把任一窗格内容导出为文件：方向组按当前角色重新编码或解码，
  字节格式按目标解析为原始字节，文本格式按 UTF-8 写出；写出采用「临时文件 +
  `os.replace`」原子替换，并拒绝源文件与目标文件相同。

## 大文件与后台任务

- 单文件上限 `MAX_FILE_BYTES = 512 MiB`，读写按 1 MiB 分块并响应 `CancelToken`。
- 文本结果不超过 `INLINE_LIMIT = 2 MiB` 时内联显示，超过或来源为文件时写入
  `%TEMP%` 下的临时文件（`JobResult('file', ...)`），界面只显示路径与大小。
- `_start_job` 在后台线程执行并通过 `queue` 轮询回收结果；任务可取消，旧任务
  的迟到结果会被丢弃，关闭窗口时统一清理临时文件。
- 导入文件到字节格式窗格时仅记录 `FileInfo(path, size, modified)`，不把内容读入
  文本框；导出时再流式处理。

## 架构

```text
Tools/codecBox/codecEngine.py         95 个同层转换操作与 25 个格式声明、自测
Tools/codecBox/codecTransform.py      11 个方向性压缩/加密算法与参数规格、自测
Tools/codecBox/codecBoxCore/          Core 目录（由 codecBox.py 加入 sys.path）
Tools/codecBox/codecBox.py            业务流程：格式/算法运行、后台任务、文件原子写入、清理、自测
Tools/codecBox/codecBoxGUI.py         左右 EditorPane 界面、模式切换、参数控件与后台任务轮询
```

- `codecBox.py` 复用导出 `codecEngine` / `codecTransform` 的常量与函数，并提供
  `run_format`、`run_transform`、`export_pane`、`copy_file`、`cleanup_result`。
- 界面层只依赖 `codecBox` 与 `utils/kits/uiKit.py`（`apply_theme`、`HelpButton`、
  配色常量）；Manager 通过静态 import 闭包发现 `codecBoxCore/` 并在平铺/嵌套与
  导出、打包时保持其目录名。
