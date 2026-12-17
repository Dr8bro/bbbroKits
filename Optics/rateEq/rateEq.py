"""激光速率方程核心（纯 Python，光速常量、增益线型与纵模展开均在本模块实现）。

由原 laser.py 拆分而来，并做扩展完善：
- LevelSys 支持任意数目能级：动态增删（删除自动重编号并同步跃迁/通道）、
  能级命名、简并度、初态快照 snapshot/reset、粒子数守恒自检（含漏出光子）
- 跃迁类型：'S' 无辐射弛豫、'A' 自发辐射（按增益线型分配到纵模，
  仅 β 份额进入激射模，β 可配）、
  'sigma' 受激（发射/吸收；value 均为发射截面，吸收自动乘 g_up/g_lo
  并以光子数为上限）、'P' 泵浦（速率可为常数或 callable(t) 时变函数）
- 受激项半隐式更新，大步长下仍稳定且粒子数守恒
- 内置 7 个预设增益介质（PRESETS）：Nd:YAG 四能级、Nd:YVO4 四能级、
  红宝石三能级、Yb:YAG 准三能级（含再吸收）、钛宝石、CO2（含 N2 储库）、
  Er:YAG 自终止跃迁
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '激光速率方程工作台：多能级/泵浦/光子数动力学',
    'features': ['7 种预设增益介质系统', '能级/跃迁表格任意编辑', '分块仿真与完整时域轨迹'],
}
import math


C = 299792458.0
C_CGS = 2.99792458e10
FLAGS = ('S', 'A', 'sigma', 'P')


def widening(fre0=500.0, fre=510.0, deltFre=5.0, widType='lorentz'):
    """归一化增益线型（峰值积分为 1），频率单位自洽（建议 THz）。"""
    x = 2 * (fre - fre0) / deltFre
    if widType == 'lorentz':
        return 2 / (math.pi * deltFre) / (1 + x * x)
    if widType == 'gauss':
        return (2 / deltFre) * math.sqrt(math.log(2) / math.pi) \
            * math.exp(-math.log(2) * x * x)
    if widType == 'rect':
        return 1 / deltFre if abs(x) <= 1 else 0.0
    raise ValueError(f'未知线型：{widType}')


def long_modes(fre0=300.0, deltFre=0.1, dCavity=0.1, widType='lorentz'):
    """增益带宽内的纵模：返回 (频率列表 THz, 增益列表)。"""
    if dCavity <= 0:
        raise ValueError('腔长必须为正')
    spacing = 0.5 * C / dCavity * 1e-12
    q0 = round(fre0 / spacing)
    half = int(deltFre / spacing) + 1
    fres, gains = [], []
    for q in range(q0 - half, q0 + half + 1):
        fre = q * spacing
        if abs(fre - fre0) <= deltFre + 1e-12:
            fres.append(fre)
            gains.append(widening(fre0, fre, deltFre, widType))
    return fres, gains


class LevelSys:
    """多能级速率方程模型。

    能级能量单位 cm^-1；光子按通道 (上能级, 下能级) 分模存储，
    通道键统一为 (max, min)。setPhoton 建立通道时若给 dCavity/deltFre
    则按纵模展开，否则单模。beta 为自发辐射进入激射模的比例：
    β=1 时自发辐射全部喂入腔模（高 β 微腔，阈值被抹平）；
    β<<1 时呈现经典的阈值与弛豫尖峰（普通激光器）。
    """

    def __init__(self, volume=1.0, beta=1.0):
        self.levels = []        # [{'index','name','energy','num','deg'}]
        self.eins = []          # [{'from','to','flag','value'}]
        self.channels = {}      # (up,lo) -> {'waves','gains'}
        self.photons = {}       # (up,lo) -> [每模光子数]
        self.loss = 0.0         # 光子损耗率 s^-1
        self.qswitch = None     # func(t) -> 损耗倍率
        self.records = []
        self.t = 0.0
        self.leaked = 0.0       # 经腔损耗输出的累计光子数（计入守恒）
        self.radiated = 0.0     # 未进入激射模的自发辐射累计（不计入守恒）
        self.volume = volume    # 模体积 cm^3
        self.beta = beta        # 自发辐射进入激射模的比例（0<β≤1）
        self._init = None

    # ---------- 能级管理 ----------

    def addLevel(self, energy=0.0, num=0.0, deg=1, name=''):
        """追加能级，返回其序号。"""
        idx = len(self.levels)
        self.levels.append({'index': idx, 'name': name,
                            'energy': float(energy), 'num': float(num),
                            'deg': max(1, int(deg))})
        return idx

    def _checkIdx(self, i):
        if not 0 <= i < len(self.levels):
            raise ValueError(f'能级序号 {i} 超出范围（共 {len(self.levels)} 级）')

    def setPopulation(self, idx, num):
        self._checkIdx(idx)
        self.levels[idx]['num'] = max(0.0, float(num))

    def removeLevel(self, idx):
        """删除能级：其后能级自动重编号，相关跃迁与通道一并移除。"""
        self._checkIdx(idx)
        self.levels.pop(idx)
        for j, lv in enumerate(self.levels):
            lv['index'] = j
        eins = []
        for e in self.eins:
            if e['from'] == idx or e['to'] == idx:
                continue
            e = dict(e)
            e['from'] -= e['from'] > idx
            e['to'] -= e['to'] > idx
            eins.append(e)
        self.eins = eins
        chans, phs = {}, {}
        for key, ch in self.channels.items():
            up, lo = key
            if up == idx or lo == idx:
                continue
            k2 = (up - (up > idx), lo - (lo > idx))
            chans[k2] = ch
            phs[k2] = list(self.photons[key])
        self.channels, self.photons = chans, phs

    def levelWave(self, fr, to):
        """两能级跃迁波长 nm（由能量差计算，供展示）。"""
        self._checkIdx(fr)
        self._checkIdx(to)
        dE = abs(self.levels[fr]['energy'] - self.levels[to]['energy'])
        return round(1e7 / dE, 4) if dE > 0 else float('inf')

    # ---------- 跃迁与通道 ----------

    def setTransition(self, fr, to, flag='S', value=0.0):
        """添加/替换一条跃迁（同 from-to-flag 唯一）。"""
        if flag not in FLAGS:
            raise ValueError(f'未知跃迁类型：{flag}（可选 {FLAGS}）')
        self._checkIdx(fr)
        self._checkIdx(to)
        if fr == to:
            raise ValueError('跃迁两端能级必须不同')
        if callable(value):
            if flag != 'P':
                raise ValueError('仅泵浦 P 允许时变速率函数')
        elif value < 0:
            raise ValueError('跃迁速率/截面必须非负')
        self.eins = [e for e in self.eins
                     if not (e['from'] == fr and e['to'] == to
                             and e['flag'] == flag)]
        self.eins.append({'from': fr, 'to': to, 'flag': flag, 'value': value})

    def removeTransition(self, fr, to, flag):
        self.eins = [e for e in self.eins
                     if not (e['from'] == fr and e['to'] == to
                             and e['flag'] == flag)]

    def setPump(self, fr, to, rate=1.0):
        self.setTransition(fr, to, 'P', rate)

    def setPhoton(self, frId=0, toId=1, dCavity=0.0, fre0=0.0,
                  deltFre=0.0, widType='lorentz'):
        """建立辐射通道；dCavity>0 且 deltFre>0 时按纵模展开，否则单模。"""
        self._checkIdx(frId)
        self._checkIdx(toId)
        key = (max(frId, toId), min(frId, toId))
        dE = abs(self.levels[key[0]]['energy'] - self.levels[key[1]]['energy'])
        if dE <= 0:
            raise ValueError('通道两能级能量差必须为正')
        wave = round(1e7 / dE, 5)      # nm
        if dCavity > 0 and deltFre > 0:
            fres, gains = long_modes(fre0, deltFre, dCavity, widType)
            waves = [round(C / (fre * 1e12) * 1e9, 5) for fre in fres]
        else:
            waves, gains = [wave], [1.0]
        self.channels[key] = {'waves': waves, 'gains': gains}
        self.photons[key] = [0.0] * len(waves)

    def seedPhotons(self, fr, to, total=0.0):
        """向通道均匀注入种子光子（模拟自发辐射噪声启动）。"""
        key = self._channel(fr, to)
        ph = self.photons[key]
        for i in range(len(ph)):
            ph[i] += total / len(ph)

    def setLoss(self, loss=0.0):
        """光子损耗率（1/s）。"""
        self.loss = loss

    def setQSwitch(self, func=None):
        """func(t) 返回损耗倍率；None 关闭 Q 开关。"""
        self.qswitch = func

    def _channel(self, fr, to):
        key = (max(fr, to), min(fr, to))
        if key not in self.channels:
            self.setPhoton(key[0], key[1])
        return key

    def ensureChannels(self):
        """为所有 A/sigma 跃迁预建单模辐射通道（多模通道需先 setPhoton）。"""
        for e in self.eins:
            if e['flag'] in ('A', 'sigma'):
                self._channel(e['from'], e['to'])

    # ---------- 快照 / 复位 / 统计 ----------

    def snapshot(self):
        """记录当前粒子数与光子数为初态（reset 恢复到此状态）。"""
        self._init = {'nums': [lv['num'] for lv in self.levels],
                      'photons': {k: list(v) for k, v in self.photons.items()}}

    def reset(self):
        """恢复到 snapshot 初态，清空记录、时间与漏出计数。"""
        if self._init is None:
            self.snapshot()
            return
        for lv, n in zip(self.levels, self._init['nums']):
            lv['num'] = n
        init_ph = self._init['photons']
        for key, ph in self.photons.items():
            src = init_ph.get(key)
            for i in range(len(ph)):
                ph[i] = src[i] if src and i < len(src) else 0.0
        self.records = []
        self.t = 0.0
        self.leaked = 0.0
        self.radiated = 0.0

    def populations(self):
        return [lv['num'] for lv in self.levels]

    def total(self):
        """当前粒子数 + 腔内光子数 + 已输出光子数（应恒等于初始总量）。"""
        return (sum(lv['num'] for lv in self.levels)
                + sum(sum(v) for v in self.photons.values()) + self.leaked)

    def threshold(self, fr, to):
        """通道阈值反转 N_th = δV/(σc)；无受激发射跃迁时返回 None。"""
        key = (max(fr, to), min(fr, to))
        sig = next((e['value'] for e in self.eins
                    if e['flag'] == 'sigma' and e['from'] > e['to']
                    and (e['from'], e['to']) == key), None)
        if not sig:
            return None
        return self.loss * self.volume / (sig * C_CGS)

    # ---------- 时间推进 ----------

    def oneStep(self, dt):
        nums = [lv['num'] for lv in self.levels]
        degs = [lv['deg'] for lv in self.levels]
        for e in self.eins:
            fr, to, val, flag = e['from'], e['to'], e['value'], e['flag']
            if callable(val):
                val = max(0.0, val(self.t))
            if flag == 'P':
                d = min(nums[fr], val * dt)
                nums[fr] -= d
                nums[to] += d
            elif flag == 'S':
                d = nums[fr] * (1 - math.exp(-val * dt))
                nums[fr] -= d
                nums[to] += d
            elif flag == 'A':
                key = self._channel(fr, to)
                d = nums[fr] * (1 - math.exp(-val * dt))
                nums[fr] -= d
                nums[to] += d
                ph = self.photons[key]
                w = self.channels[key]['gains']
                sw = sum(w)
                dph = d * self.beta
                self.radiated += d - dph    # 未进激射模的自发辐射
                for i in range(len(ph)):
                    ph[i] += dph * (w[i] / sw if sw > 0 else 1.0 / len(ph))
            elif flag == 'sigma':
                up, lo = max(fr, to), min(fr, to)
                key = self._channel(fr, to)
                ph = self.photons[key]
                ntot = sum(ph)
                if fr > to:                       # 受激发射
                    K = val * C_CGS * ntot / self.volume
                    ex = math.exp(-K * dt)
                    d = nums[up] * (1 - ex)
                    nums[up] -= d
                    nums[lo] += d
                    if ntot > 0:
                        for i in range(len(ph)):
                            ph[i] += d * ph[i] / ntot
                    elif ph:
                        ph[0] += d
                else:                             # 受激吸收（g_up/g_lo 修正）
                    ratio = degs[to] / degs[fr]
                    K = ratio * val * C_CGS * ntot / self.volume
                    ex = math.exp(-K * dt)
                    # 吸收的原子数不能超过可用光子数（每光子最多激发一个）
                    d = min(nums[fr] * (1 - ex), ntot)
                    nums[fr] -= d
                    nums[to] += d
                    if ntot > 0:
                        for i in range(len(ph)):
                            ph[i] -= d * ph[i] / ntot
        loss = self.loss * (self.qswitch(self.t) if self.qswitch else 1.0)
        if loss > 0:
            fac = math.exp(-loss * dt)
            for ph in self.photons.values():
                for i in range(len(ph)):
                    self.leaked += ph[i] * (1 - fac)
                    ph[i] *= fac
        for lv, n in zip(self.levels, nums):
            lv['num'] = max(0.0, n)
        self.t += dt
        self.records.append(
            {'t': self.t,
             'n': tuple(lv['num'] for lv in self.levels),
             'ph': {k: sum(v) for k, v in self.photons.items()}})

    def run(self, steps=1000, dt=1e-9):
        for _ in range(steps):
            self.oneStep(dt)
        return self.records


# ---------------- 预设增益介质 ----------------

def preset_ndyag(pump=2e15, loss=1e6):
    """Nd:YAG 四能级（1064 nm）：0→3 泵浦 808 nm，3→2 / 1→0 快弛豫，
    2→1 激光，τ(⁴F3/2)=230 µs，σ=2.8×10⁻¹⁹ cm²。"""
    sys = LevelSys(volume=1e-3, beta=1e-5)
    sys.addLevel(0, 1.38e20, 1, '⁴I₉/₂ 基态')
    sys.addLevel(2110, 0, 1, '⁴I₁₁/₂ 激光下')
    sys.addLevel(11503, 0, 1, '⁴F₃/₂ 激光上')
    sys.addLevel(12376, 0, 1, '⁴F₅/₂ 泵浦带')
    sys.setPhoton(2, 1)
    sys.setPump(0, 3, pump)
    sys.setTransition(3, 2, 'S', 5e7)
    sys.setTransition(2, 1, 'sigma', 2.8e-19)
    sys.setTransition(2, 1, 'A', 1e6 / 230)
    sys.setTransition(1, 0, 'S', 5e7)
    sys.setLoss(loss)
    sys.snapshot()
    return sys


def preset_ndyvo4(pump=5e14, loss=1e6):
    """Nd:YVO4 四能级（1064 nm）：σ=1.5×10⁻¹⁸ cm² 约为 YAG 的 5 倍，
    τ=98 µs，阈值更低、尖峰更早。"""
    sys = LevelSys(volume=1e-3, beta=1e-5)
    sys.addLevel(0, 1.38e20, 1, '⁴I₉/₂ 基态')
    sys.addLevel(2113, 0, 1, '⁴I₁₁/₂ 激光下')
    sys.addLevel(11506, 0, 1, '⁴F₃/₂ 激光上')
    sys.addLevel(12360, 0, 1, '⁴F₅/₂ 泵浦带')
    sys.setPhoton(2, 1)
    sys.setPump(0, 3, pump)
    sys.setTransition(3, 2, 'S', 5e7)
    sys.setTransition(2, 1, 'sigma', 1.5e-18)
    sys.setTransition(2, 1, 'A', 1e6 / 98)
    sys.setTransition(1, 0, 'S', 5e7)
    sys.setLoss(loss)
    sys.snapshot()
    return sys


def preset_ruby(pump=3e20, loss=1e6):
    """红宝石三能级（Cr³⁺:Al₂O₃，R1 线 694.3 nm）：0→2 绿光泵浦，
    2→1 快弛豫，1→0 激光；τ=3 ms，σ=2.5×10⁻²⁰ cm²。
    三能级须泵过总粒子数一半才出现反转；含基态再吸收通道。
    粒子数按真实掺杂密度取值（1.6×10¹⁹ cm⁻³ × 1 mm³）。"""
    sys = LevelSys(volume=1e-3, beta=1e-5)
    sys.addLevel(0, 1.6e16, 1, '⁴A₂ 基态')
    sys.addLevel(14404, 0, 1, '²E 激光上（亚稳）')
    sys.addLevel(18000, 0, 1, '⁴F₂ 泵浦带')
    sys.setPhoton(1, 0)
    sys.setPump(0, 2, pump)
    sys.setTransition(2, 1, 'S', 1e8)
    sys.setTransition(1, 0, 'sigma', 2.5e-20)
    sys.setTransition(0, 1, 'sigma', 2.5e-20)   # 基态再吸收（三能级本质）
    sys.setTransition(1, 0, 'A', 1e3 / 3)
    sys.setLoss(loss)
    sys.snapshot()
    return sys


def preset_ybyag(pump=3e16, loss=1e6):
    """Yb:YAG 准三能级（1030 nm）：下激光能级为基态流形中 612 cm⁻¹
    的 Stark 子能级，室温热布居 ~5%，含再吸收通道 1→2；
    τ=0.95 ms，σ=2.1×10⁻²⁰ cm²，940 nm 泵浦经储库能级 3。"""
    sys = LevelSys(volume=1e-3, beta=1e-5)
    n_tot = 7e17
    n1_0 = 0.05 * n_tot
    sys.addLevel(0, n_tot - n1_0, 1, '²F₇/₂ 基态子能级')
    sys.addLevel(612, n1_0, 1, '²F₇/₂ 激光下（热布居）')
    sys.addLevel(10320, 0, 1, '²F₅/₂ 激光上')
    sys.addLevel(10638, 0, 1, '泵浦能级（940 nm）')
    sys.setPhoton(2, 1)
    sys.setPump(0, 3, pump)
    sys.setTransition(3, 2, 'S', 1e8)
    sys.setTransition(2, 1, 'sigma', 2.1e-20)
    sys.setTransition(1, 2, 'sigma', 2.1e-20)   # 再吸收
    sys.setTransition(2, 1, 'A', 1e6 / 950)
    sys.setTransition(1, 0, 'S', 1e5)
    sys.setLoss(loss)
    sys.snapshot()
    return sys


def preset_tisapph(pump=2e17, loss=1e6):
    """钛宝石 Ti:Al₂O₃ 四能级（800 nm 可调谐）：532 nm 泵浦至能级 3，
    超快弛豫至激光上能级；τ=3.2 µs，σ=4×10⁻¹⁹ cm²，宽增益带宽。"""
    sys = LevelSys(volume=1e-3, beta=1e-5)
    sys.addLevel(0, 1.38e20, 1, '²T₂ 基态')
    sys.addLevel(2000, 0, 1, '²E 激光下')
    sys.addLevel(14500, 0, 1, '²E 激光上')
    sys.addLevel(18800, 0, 1, '泵浦带（532 nm）')
    sys.setPhoton(2, 1)
    sys.setPump(0, 3, pump)
    sys.setTransition(3, 2, 'S', 1e11)
    sys.setTransition(2, 1, 'sigma', 4e-19)
    sys.setTransition(2, 1, 'A', 1 / 3.2e-6)
    sys.setTransition(1, 0, 'S', 1e11)
    sys.setLoss(loss)
    sys.snapshot()
    return sys


def preset_co2(pump=1e15, loss=1e6):
    """CO2 分子激光四能级（10.4 µm）：放电激励 N₂(v=1) 储库能级 3，
    共振转移至 (00⁰1) 上激光能级；下激光能级 (10⁰0) 靠 V-T 弛豫
    排空（较慢，易形成瓶颈），σ≈1.1×10⁻¹⁸ cm²。"""
    sys = LevelSys(volume=1e-3, beta=1e-5)
    sys.addLevel(0, 1.38e20, 1, '(00⁰0) 基态')
    sys.addLevel(1388, 0, 1, '(10⁰0) 激光下')
    sys.addLevel(2349, 0, 1, '(00⁰1) 激光上')
    sys.addLevel(2331, 0, 1, 'N₂(v=1) 储库')
    sys.setPhoton(2, 1)
    sys.setPump(0, 3, pump)
    sys.setTransition(3, 2, 'S', 5e6)
    sys.setTransition(2, 1, 'sigma', 1.1e-18)
    sys.setTransition(2, 1, 'A', 250.0)
    sys.setTransition(1, 0, 'S', 5e4)
    sys.setLoss(loss)
    sys.snapshot()
    return sys


def preset_eryag(pump=1e17, loss=1e6):
    """Er:YAG 自终止跃迁（2.94 µm）：⁴I₁₁/₂ → ⁴I₁₃/₂；下激光能级
    ⁴I₁₃/₂ 为长寿命亚稳态（~2 ms）且计入再吸收，反转随脉冲进行
    被下能级积累吞噬，激光自行终止。σ=1.5×10⁻²⁰ cm²，τ(上)=200 µs。"""
    sys = LevelSys(volume=1e-3, beta=1e-5)
    sys.addLevel(0, 1.38e20, 1, '⁴I₁₅/₂ 基态')
    sys.addLevel(6400, 0, 1, '⁴I₁₃/₂ 激光下（亚稳）')
    sys.addLevel(9800, 0, 1, '⁴I₁₁/₂ 激光上')
    sys.addLevel(12500, 0, 1, '泵浦带（800 nm）')
    sys.setPhoton(2, 1)
    sys.setPump(0, 3, pump)
    sys.setTransition(3, 2, 'S', 1e7)
    sys.setTransition(2, 1, 'sigma', 1.5e-20)
    sys.setTransition(1, 2, 'sigma', 1.5e-20)   # 再吸收
    sys.setTransition(2, 1, 'A', 1e6 / 200)
    sys.setTransition(1, 0, 'S', 1e6 / 2000)
    sys.setLoss(loss)
    sys.snapshot()
    return sys


PRESETS = (
    {'key': 'ndyag', 'name': 'Nd:YAG 四能级（1064 nm）',
     'build': preset_ndyag, 'pump': 2e15, 'loss': 1e6,
     'steps': 30000, 'dt': 1e-8, 'channel': (2, 1),
     'desc': '0→3 泵浦（808 nm），3→2 与 1→0 快弛豫，2→1 激光；'
             'τ = 230 µs，σ = 2.8×10⁻¹⁹ cm²，V = 1 mm³。'
             '默认参数约 120 µs 越过阈值出现弛豫尖峰。'},
    {'key': 'ndyvo4', 'name': 'Nd:YVO4 四能级（1064 nm）',
     'build': preset_ndyvo4, 'pump': 5e14, 'loss': 1e6,
     'steps': 30000, 'dt': 1e-8, 'channel': (2, 1),
     'desc': '与 Nd:YAG 同构，但 σ = 1.5×10⁻¹⁸ cm²（约 5 倍）、'
             'τ = 98 µs：阈值更低，尖峰出现更早、更密。'},
    {'key': 'ruby', 'name': '红宝石三能级（694.3 nm）',
     'build': preset_ruby, 'pump': 3e20, 'loss': 1e6,
     'steps': 30000, 'dt': 1e-8, 'channel': (1, 0),
     'desc': 'Cr³⁺:Al₂O₃，激光下能级即基态：须泵过总粒子数一半'
             '才形成反转，阈值高；τ = 3 ms，σ = 2.5×10⁻²⁰ cm²，'
             '绿光 555 nm 泵浦至 ⁴F₂ 后快弛豫到 ²E 亚稳态，'
             '含基态再吸收，呈现三能级巨脉冲尖峰。'},
    {'key': 'ybyag', 'name': 'Yb:YAG 准三能级（1030 nm）',
     'build': preset_ybyag, 'pump': 3e16, 'loss': 1e6,
     'steps': 40000, 'dt': 1e-8, 'channel': (2, 1),
     'desc': '下激光能级是基态流形中 612 cm⁻¹ 的 Stark 子能级，'
             '室温热布居约 5%，含再吸收通道 1→2；940 nm 泵浦，'
             'τ = 0.95 ms，σ = 2.1×10⁻²⁰ cm²。阈值须克服热布居。'},
    {'key': 'tisapph', 'name': '钛宝石四能级（800 nm）',
     'build': preset_tisapph, 'pump': 2e17, 'loss': 1e6,
     'steps': 40000, 'dt': 2e-9, 'channel': (2, 1),
     'desc': 'Ti:Al₂O₃，532 nm 泵浦；上能级寿命仅 3.2 µs、'
             'σ = 4×10⁻¹⁹ cm²：须强泵浦维持反转，'
             '弛豫振荡频率高，接近连续运转。'},
    {'key': 'co2', 'name': 'CO2 分子激光（10.4 µm）',
     'build': preset_co2, 'pump': 1e15, 'loss': 1e6,
     'steps': 30000, 'dt': 1e-8, 'channel': (2, 1),
     'desc': '放电激励 N₂(v=1) 储库能级，共振转移至 (00⁰1)；'
             '下激光能级 (10⁰0) 经 V-T 弛豫排空较慢，易成瓶颈；'
             'σ ≈ 1.1×10⁻¹⁸ cm²，中红外输出。'},
    {'key': 'eryag', 'name': 'Er:YAG 自终止（2.94 µm）',
     'build': preset_eryag, 'pump': 1e17, 'loss': 1e6,
     'steps': 50000, 'dt': 1e-8, 'channel': (2, 1),
     'desc': '⁴I₁₁/₂ → ⁴I₁₃/₂ 跃迁；下激光能级为长寿命亚稳态'
             '（~2 ms）且计入再吸收：脉冲把粒子堆积到下能级后'
             '增益自行熄灭（自终止），呈现单簇脉冲。'},
)


def build_preset(key, pump=None, loss=None):
    """按 key 构建预设系统；pump/loss 为 None 时用预设默认值。"""
    meta = next((m for m in PRESETS if m['key'] == key), None)
    if meta is None:
        raise ValueError(f'未知预设：{key}')
    return meta['build'](meta['pump'] if pump is None else pump,
                         meta['loss'] if loss is None else loss)


def NdYAG(pump=2e15, loss=1e6, steps=30000, dt=1e-8):
    """Nd:YAG 四能级示例：构建并直接运行，返回系统对象。"""
    sys = preset_ndyag(pump, loss)
    sys.run(steps, dt)
    return sys


# ---------------- 自检 ----------------

def _self_test():
    n_ok = 0

    def ok(cond, msg):
        nonlocal n_ok
        print(f"[{'OK' if cond else 'FAIL'}] {msg}")
        if not cond:
            raise AssertionError(msg)
        n_ok += 1

    # Nd:YAG：应出现激光尖峰且（粒子+腔内光子+腔输出光子）严格守恒
    sys = NdYAG()
    rec = sys.records
    key = (2, 1)
    peak = max(r['ph'][key] for r in rec)
    n0 = sum(sys._init['nums'])
    ok(peak > 1e6, f'Nd:YAG 峰值光子数 {peak:.3e}')
    ok(abs(sys.total() - n0) / n0 < 1e-6,
       f'守恒：相对偏差 {abs(sys.total() - n0) / n0:.2e}，'
       f'腔输出 {sys.leaked:.3e}，模外自发辐射 {sys.radiated:.3e}')
    ok(all(n >= 0 for r in rec for n in r['n']), '各能级布居非负')
    nth = sys.threshold(2, 1)
    nth_expect = 1e6 * 1e-3 / (2.8e-19 * C_CGS)
    first = next(r['t'] for r in rec if r['ph'][key] > 0.5 * peak)
    ok(nth is not None and abs(nth - nth_expect) / nth_expect < 1e-9,
       f'阈值反转 N_th = {nth:.3e}（解析值 {nth_expect:.3e}）')
    ok(0 < first < rec[-1]['t'],
       f'首个尖峰 t = {first * 1e6:.0f} µs（早于仿真结束 '
       f'{rec[-1]["t"] * 1e6:.0f} µs）')

    # 受激吸收通道：光子减少、上能级布居增加
    s2 = LevelSys()
    s2.addLevel(0, 1e12, 1, 'lo')
    s2.addLevel(10000, 0, 1, 'up')
    s2.setPhoton(1, 0)
    s2.seedPhotons(1, 0, 1e10)
    s2.setTransition(0, 1, 'sigma', 1e-19)
    s2.oneStep(1e-9)
    ok(s2.levels[1]['num'] > 0 and s2.photons[(1, 0)][0] < 1e10,
       '吸收通道：光子减少、上能级布居增加')

    # 简并度：吸收速率应放大 g_up/g_lo 倍
    s3 = LevelSys()
    s3.addLevel(0, 1e12, 2, 'lo')      # g_lo = 2
    s3.addLevel(10000, 0, 4, 'up')     # g_up = 4
    s3.setPhoton(1, 0)
    s3.seedPhotons(1, 0, 1e10)
    s3.setTransition(0, 1, 'sigma', 1e-19)
    s3.oneStep(1e-9)
    ref = LevelSys()
    ref.addLevel(0, 1e12, 1)
    ref.addLevel(10000, 0, 1)
    ref.setPhoton(1, 0)
    ref.seedPhotons(1, 0, 1e10)
    ref.setTransition(0, 1, 'sigma', 1e-19)
    ref.oneStep(1e-9)
    ok(abs(s3.levels[1]['num'] - 2 * ref.levels[1]['num'])
       / ref.levels[1]['num'] < 1e-6,
       '简并吸收：g_up/g_lo = 2 倍速率')

    # 能级删除与重编号
    s4 = preset_ndyag()
    s4.removeLevel(3)
    ok(len(s4.levels) == 3 and not any(e['flag'] == 'P' for e in s4.eins)
       and all(e['to'] < 3 for e in s4.eins),
       f'删除泵浦带后剩 {len(s4.levels)} 级，P 跃迁随之移除')

    # 时变泵浦（方波调制）
    s5 = preset_ndyag()
    s5.setPump(0, 3, lambda t: 2e15 if (t * 1e6) % 200 < 100 else 0.0)
    s5.run(20000, 1e-8)
    ok(abs(s5.total() - 1.38e20) / 1.38e20 < 1e-6, '时变泵浦下仍守恒')

    # 多纵模通道：自发辐射按线型权重分配
    s6 = LevelSys(volume=1e-3)
    s6.addLevel(0, 0, 1)
    s6.addLevel(28353, 1e12, 1)         # ~352.7 nm，对应 fre0 ≈ 850 THz
    s6.setPhoton(1, 0, dCavity=0.1, fre0=850.0, deltFre=0.5)
    nmode = len(s6.photons[(1, 0)])
    s6.setTransition(1, 0, 'A', 1e6)
    s6.run(100, 1e-8)
    ph = s6.photons[(1, 0)]
    ok(nmode > 3 and max(ph) > 2 * min(ph),
       f'多纵模通道 {nmode} 模，自发辐射按线型分配'
       f'（峰/谷 = {max(ph) / max(min(ph), 1e-30):.1f}）')

    # 全部预设：短时运行应稳定、非负、守恒
    for meta in PRESETS:
        s = meta['build'](meta['pump'], meta['loss'])
        n_init = s.total()
        s.run(min(meta['steps'], 5000), meta['dt'])
        finite = all(math.isfinite(n) for r in s.records for n in r['n'])
        nonneg = all(n >= 0 for r in s.records for n in r['n'])
        cons = abs(s.total() - n_init) <= 1e-6 * max(n_init, 1.0)
        ok(finite and nonneg and cons, f'预设 {meta["key"]} 短时运行正常')

    # 长时运行：各预设应产生光子（出光）
    for meta in PRESETS:
        s = meta['build'](meta['pump'], meta['loss'])
        s.run(meta['steps'], meta['dt'])
        key = meta['channel']
        peak = max(r['ph'].get(key, 0.0) for r in s.records)
        ok(peak > 1e3, f'预设 {meta["key"]} 峰值光子 {peak:.3e}')
    print(f'RATEEQ_SELFTEST_OK {n_ok}')


if __name__ == '__main__':
    _self_test()
