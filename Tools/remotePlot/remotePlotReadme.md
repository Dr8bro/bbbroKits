# remotePlot — TCP 远程绘图

![remotePlot 界面](../../utils/screenshots/remotePlot.png)

*界面截图：测试 Client 生成的 aux-1 正弦曲线图窗。*

`remotePlot` 通过 TCP 接收 JSON 数据，为每个 **Client / 数据 ID / 图窗 ID** 创建独立绘图。界面左侧常驻 Client、图窗和封禁三个列表；右侧 Notebook 中“服务 / 默认设置 / 测试 Client”合并为一个选项卡。每收到新图窗时，Notebook 增加对应的控制选项卡，图像则在独立弹出窗口中显示。

## 运行与依赖

- 必需：Python 3.10+、NumPy、Matplotlib、Tkinter。
- 可选：PyVista。安装且 `auto` 后端可用时，三维曲面/网格优先使用 PyVista，否则自动回退到 Matplotlib 三维。
- 服务默认只监听 `127.0.0.1:8765`；端口 `0` 表示自动分配。监听其他网卡前请先阅读安全说明。
- Manager 中运行自测、启动 GUI、导出单文件/文件夹，均遵循统一工具规则。

```bash
# 核心自测：协议、服务、九种绘图方案
python Tools/remotePlot/remotePlot.py

# 图形界面
python Tools/remotePlot/remotePlotGUI.py
```

## TCP 帧格式

每个 TCP 消息由两部分组成，不附加分隔符：

```text
4 字节无符号大端整数长度 N  |  N 字节 UTF-8 JSON 对象
```

即 Python 的 `struct.pack('>I', len(payload)) + payload`。`1 <= N <= 16 MiB`；JSON 最外层必须是对象。一个 TCP 连接可以连续发送任意数量的消息，也可以使用多个连接。

### 通用字段

| 字段 | 说明 |
|---|---|
| `type` | 消息类型：`hello`、`data`、`ping`、`bye` |
| `version` | 可选，当前协议版本为 `1` |
| `client` | Client 标识，1～128 字符；`data` 可省略并在 `hello` 后沿用 |

`hello.client` 优先作为 Client 标识。没有先发送 `hello` 时，也可以直接在首条 `data.client` 中指定；仍省略则使用远端地址。

## 消息类型

### 1. 注册 Client

```json
{
  "type": "hello",
  "version": 1,
  "client": "sensor-01"
}
```

可选。连接建立后未收到数据时，列表中显示远端地址。

### 2. 发送绘图数据

```json
{
  "type": "data",
  "client": "sensor-01",
  "data_id": "temperature",
  "window": "main",
  "scheme": "line",
  "settings": {
    "refresh": "append",
    "fps": 20,
    "max_points": 20000
  },
  "data": {
    "x": [0, 1, 2, 3],
    "y": [20, 21, 20.5, 22],
    "xlabel": "Time (s)",
    "ylabel": "Temperature (C)"
  }
}
```

- `data_id`：默认 `data`；同一 Client 下用于区分数据流。
- `window`：默认 `main`，也可使用 `window_id`。
- 同一 `data_id` 使用不同 `window`，会生成多个互不干扰的图窗。
- `scheme`：可选；省略时根据数据结构推断。**只在该图窗首次收到数据时生效**。
- `settings`：可选；与首次数据合并到当前默认设置。**后续消息中的 `scheme` 和 `settings` 均被忽略**，应在界面控制面板中修改，或重新发送一个新的 `window` ID。

### 3. 心跳与结束

```json
{"type": "ping"}
```

```json
{"type": "bye"}
```

`ping` 只更新活跃时间，不绘图；`bye` 正常结束当前连接。未知消息类型、非法帧长度或非法数据会报告错误并断开对应连接。

## 绘图方案与数据结构

`data` 必须是 JSON 对象，数值必须为有限数字，不能使用 NaN/Inf。方案自动推断的优先级为：`plots` → `series` → `vertices/faces` → 二维 `z` + `x/y` → 其他 `z` → `x/y` → `values`。

| `scheme` | `data` 布局 | 说明 |
|---|---|---|
| `line` | `{"x": [...], "y": [...]}` | 折线；`x` 省略时按样本序号生成，点少时显示标记 |
| `scatter` | `{"x": [...], "y": [...]}` | 散点；`x` 省略时按样本序号生成 |
| `multi_line` | `{"series": [{"name": "A", "x": [...], "y": [...]}]}` | 多条曲线，`name` 可选 |
| `subplots` | `{"plots": [{"data": {...}, "scheme": "line", "title": "..."}], "rows": 2, "cols": 2}` | 子图布局；最多 25 项，不支持嵌套子图 |
| `bar` | `{"labels": ["A", "B"], "values": [1, 2]}` | 柱状图；标签省略时自动编号 |
| `image` | `{"z": [[...], [...]], "x": [...], "y": [...]}` | 一维或二维 `z`；二维 `z` 也支持表面方案 |
| `heatmap` | 同上 | 热力图并显示色条 |
| `surface` | `{"x": [...], "y": [...], "z": [[...], [...]]}` | 三维曲面；`z` 为二维，`x/y` 长度分别对应列/行数 |
| `mesh` | `{"vertices": [[x,y,z], ...], "faces": [[a,b,c], ...]}` | 三维三角/四边网格；`faces` 索引从 `0` 开始 |

`xlabel`、`ylabel` 可用于二维绘图；三维曲面/网格还读取 `zlabel`。`x/y` 与 `y` 长度不一致时，只绘制公共长度部分。增量模式对 `subplots`、`image`、`heatmap`、`surface`、`mesh` 没有历史拼接语义，仍按覆盖处理。

### 子图与多线

`subplots` 的每个 `plots` 项支持 `data`、可选 `scheme`、`title` 和局部 `settings`。省略 `scheme` 时按该项数据自动推断；局部设置继承图窗设置，可单独覆盖标题、颜色、线宽、图例等。`rows/cols` 均可省略，默认按项目数量自动排列；显式布局必须能容纳全部子图。

```json
{
  "type": "data",
  "client": "demo",
  "data_id": "dashboard",
  "window": "main",
  "scheme": "subplots",
  "settings": {"title": "中文标题", "refresh": "replace"},
  "data": {
    "rows": 1,
    "cols": 2,
    "plots": [
      {
        "title": "折线",
        "scheme": "line",
        "data": {"x": [0, 1, 2], "y": [0, 1, 0]}
      },
      {
        "title": "多线",
        "scheme": "multi_line",
        "data": {
          "series": [
            {"name": "sin", "x": [0, 1, 2], "y": [0, 1, 0]},
            {"name": "cos", "x": [0, 1, 2], "y": [1, 0, -1]}
          ]
        }
      }
    ]
  }
}
```

## 刷新与坐标范围

- `refresh: "replace"`：每帧完整替换当前数据，适合实时快照。
- `refresh: "append"`：为 `line`、`scatter`、`multi_line`、`bar` 拼接历史数据，并按 `max_points` 保留末尾窗口。折线省略 `x` 时自动延续样本序号；多曲线按 `name` 合并。
- `range_mode: "auto"`：由绘图后端自动确定范围。
- `range_mode: "fixed"`：使用 `xmin/xmax`、`ymin/ymax`、`zmin/zmax`；只有下限小于上限时才应用。
- `range_mode: "sliding"`：对支持 X 值的方案，以最新 X 为中心保留 `slide_span` 宽度的窗口。

### 可用 `settings`

| 设置 | 默认值 | 取值/范围 |
|---|---|---|
| `refresh` | `replace` | `replace` / `append` |
| `range_mode` | `auto` | `auto` / `fixed` / `sliding` |
| `xmin/xmax/ymin/ymax/zmin/zmax` | `0 / 1` | 有限数字 |
| `slide_span` | `10` | `0.001 ～ 1e9` |
| `fps` | `20` | `1 ～ 120`，每图窗独立限流 |
| `max_points` | `20000` | `2 ～ 1000000`，增量历史上限 |
| `line_width` | `1.5` | `0.1 ～ 20` |
| `marker_size` | `4` | `0.1 ～ 50` |
| `color` | `#1f77b4` | 颜色字符串 |
| `colormap` | `viridis` | Matplotlib/PyVista 色图名 |
| `backend` | `auto` | `auto` / `matplotlib` / `pyvista` |
| `camera` | `iso` | `iso` / `xy` / `xz` / `yz`，PyVista 三维视角 |
| `title` | 自动生成 | 最多 256 字符 |
| `grid` / `legend` / `equal_aspect` | `true` / `true` / `false` | 布尔值 |

默认字体为 **Times New Roman**，遇到中文时回退到 **SimSun（宋体）**；标题、轴标签、刻度、图例和色条均使用该字体顺序。

渲染由两个后台工作线程完成；同一图窗等待渲染时只保留最新快照，避免网络或绘图阻塞 Tk 主线程。已经完成的中间帧会继续显示，不会仅因为更新数据已到达就丢弃；状态栏的“等待 N 帧”表示后台仍有积压。`line`、`scatter`、`multi_line` 复用 Figure、坐标轴和 artist 增量更新，以降低连续帧耗时；样式或方案变化时自动重建。其他方案使用完整重绘。网络线程不直接访问 UI。

## Python 发送示例

```python
import json
import socket
import struct

message = {
    "type": "data",
    "client": "demo",
    "data_id": "wave",
    "window": "main",
    "scheme": "line",
    "settings": {"refresh": "replace", "fps": 20},
    "data": {"x": [0, 1, 2, 3], "y": [0, 1, 0, -1]},
}
payload = json.dumps(message, ensure_ascii=False).encode("utf-8")
frame = struct.pack(">I", len(payload)) + payload

with socket.create_connection(("127.0.0.1", 8765), timeout=3) as sock:
    sock.sendall(frame)
```

需要持续发送时，对每条消息重复上述组帧与 `sendall`，或复用本工具公开的 `encode_message()`。协议没有 ACK、重传或消息序号，不适用于要求严格可靠交付的场景。

## 测试 Client 与界面操作

“服务 / 默认设置 / 测试 Client”选项卡可直接启动服务、修改未来图窗的默认值，并以九种方案持续发送测试数据。测试 Client 默认同时创建 `main` 和 `aux-1`，用于验证同一数据 ID 的多图窗行为；`subplots` 测试同时包含折线、多线、柱状图和热力图。

左侧列表支持选择、打开图窗、封禁 Client/图窗以及解除封禁。图窗封禁只拦截对应 `(Client, data_id, window)`；Client 封禁同时断开连接并移除该 Client 的图窗。每个控制选项卡支持暂停/恢复、清空、关闭、显示图像和实时修改绘图设置。关闭控制选项卡或图像弹出窗口时，两者会同时移除。

## 安全说明

该协议**没有身份认证、加密、授权或发送频率限制**。默认回环监听可避免直接暴露到局域网；若必须从其他机器接入，应仅在可信网络中使用，并通过防火墙、VPN 或带认证的安全隧道限制访问。不要直接暴露到公网，也不要发送敏感数据。
