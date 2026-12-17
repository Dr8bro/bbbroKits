"""原子结构计算模块（纯 Python，无第三方依赖）。

功能：
- 内嵌 118 种元素的基态电子组态数据
- Atom 类：电子组态、电离、未满亚层
- 微观态枚举法计算原子态（谱项符号），按洪特规则排序
- 朗德 g 因子、同组态内 M1 允许跃迁
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '原子物理演示：能级/跃迁/谱项（Toplevel 多窗口）',
    'features': ['118 元素周期表主窗口', '微观态枚举求谱项与洪特排序', '逐级电离与同组态 M1 跃迁'],
}
from itertools import combinations, product
from collections import Counter

SUBSHELL_LETTERS = 'spdfg'
TERM_LETTERS = 'SPDFGHIKLMNOPQRSTUVWXYZ'  # 谱项字母，按惯例跳过 J

_SUP = str.maketrans('0123456789+', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺')
_SUB = str.maketrans('0123456789', '₀₁₂₃₄₅₆₇₈₉')

# 稀有气体实（闭壳层）
_NOBLE_CONFIGS = {
    'He': '1s2',
    'Ne': '1s2 2s2 2p6',
    'Ar': '1s2 2s2 2p6 3s2 3p6',
    'Kr': '1s2 2s2 2p6 3s2 3p6 3d10 4s2 4p6',
    'Xe': '1s2 2s2 2p6 3s2 3p6 3d10 4s2 4p6 4d10 5s2 5p6',
    'Rn': '1s2 2s2 2p6 3s2 3p6 3d10 4s2 4p6 4d10 5s2 5p6 4f14 5d10 6s2 6p6',
}

# (符号, 英文名, 中文名, 稀有气体实, 价层组态)
ELEMENTS = [
    ('H',  'Hydrogen',     '氢',   '',   '1s1'),
    ('He', 'Helium',       '氦',   '',   '1s2'),
    ('Li', 'Lithium',      '锂',   'He', '2s1'),
    ('Be', 'Beryllium',    '铍',   'He', '2s2'),
    ('B',  'Boron',        '硼',   'He', '2s2 2p1'),
    ('C',  'Carbon',       '碳',   'He', '2s2 2p2'),
    ('N',  'Nitrogen',     '氮',   'He', '2s2 2p3'),
    ('O',  'Oxygen',       '氧',   'He', '2s2 2p4'),
    ('F',  'Fluorine',     '氟',   'He', '2s2 2p5'),
    ('Ne', 'Neon',         '氖',   'He', '2s2 2p6'),
    ('Na', 'Sodium',       '钠',   'Ne', '3s1'),
    ('Mg', 'Magnesium',    '镁',   'Ne', '3s2'),
    ('Al', 'Aluminium',    '铝',   'Ne', '3s2 3p1'),
    ('Si', 'Silicon',      '硅',   'Ne', '3s2 3p2'),
    ('P',  'Phosphorus',   '磷',   'Ne', '3s2 3p3'),
    ('S',  'Sulfur',       '硫',   'Ne', '3s2 3p4'),
    ('Cl', 'Chlorine',     '氯',   'Ne', '3s2 3p5'),
    ('Ar', 'Argon',        '氩',   'Ne', '3s2 3p6'),
    ('K',  'Potassium',    '钾',   'Ar', '4s1'),
    ('Ca', 'Calcium',      '钙',   'Ar', '4s2'),
    ('Sc', 'Scandium',     '钪',   'Ar', '3d1 4s2'),
    ('Ti', 'Titanium',     '钛',   'Ar', '3d2 4s2'),
    ('V',  'Vanadium',     '钒',   'Ar', '3d3 4s2'),
    ('Cr', 'Chromium',     '铬',   'Ar', '3d5 4s1'),
    ('Mn', 'Manganese',    '锰',   'Ar', '3d5 4s2'),
    ('Fe', 'Iron',         '铁',   'Ar', '3d6 4s2'),
    ('Co', 'Cobalt',       '钴',   'Ar', '3d7 4s2'),
    ('Ni', 'Nickel',       '镍',   'Ar', '3d8 4s2'),
    ('Cu', 'Copper',       '铜',   'Ar', '3d10 4s1'),
    ('Zn', 'Zinc',         '锌',   'Ar', '3d10 4s2'),
    ('Ga', 'Gallium',      '镓',   'Ar', '3d10 4s2 4p1'),
    ('Ge', 'Germanium',    '锗',   'Ar', '3d10 4s2 4p2'),
    ('As', 'Arsenic',      '砷',   'Ar', '3d10 4s2 4p3'),
    ('Se', 'Selenium',     '硒',   'Ar', '3d10 4s2 4p4'),
    ('Br', 'Bromine',      '溴',   'Ar', '3d10 4s2 4p5'),
    ('Kr', 'Krypton',      '氪',   'Ar', '3d10 4s2 4p6'),
    ('Rb', 'Rubidium',     '铷',   'Kr', '5s1'),
    ('Sr', 'Strontium',    '锶',   'Kr', '5s2'),
    ('Y',  'Yttrium',      '钇',   'Kr', '4d1 5s2'),
    ('Zr', 'Zirconium',    '锆',   'Kr', '4d2 5s2'),
    ('Nb', 'Niobium',      '铌',   'Kr', '4d4 5s1'),
    ('Mo', 'Molybdenum',   '钼',   'Kr', '4d5 5s1'),
    ('Tc', 'Technetium',   '锝',   'Kr', '4d5 5s2'),
    ('Ru', 'Ruthenium',    '钌',   'Kr', '4d7 5s1'),
    ('Rh', 'Rhodium',      '铑',   'Kr', '4d8 5s1'),
    ('Pd', 'Palladium',    '钯',   'Kr', '4d10'),
    ('Ag', 'Silver',       '银',   'Kr', '4d10 5s1'),
    ('Cd', 'Cadmium',      '镉',   'Kr', '4d10 5s2'),
    ('In', 'Indium',       '铟',   'Kr', '4d10 5s2 5p1'),
    ('Sn', 'Tin',          '锡',   'Kr', '4d10 5s2 5p2'),
    ('Sb', 'Antimony',     '锑',   'Kr', '4d10 5s2 5p3'),
    ('Te', 'Tellurium',    '碲',   'Kr', '4d10 5s2 5p4'),
    ('I',  'Iodine',       '碘',   'Kr', '4d10 5s2 5p5'),
    ('Xe', 'Xenon',        '氙',   'Kr', '4d10 5s2 5p6'),
    ('Cs', 'Cesium',       '铯',   'Xe', '6s1'),
    ('Ba', 'Barium',       '钡',   'Xe', '6s2'),
    ('La', 'Lanthanum',    '镧',   'Xe', '5d1 6s2'),
    ('Ce', 'Cerium',       '铈',   'Xe', '4f1 5d1 6s2'),
    ('Pr', 'Praseodymium', '镨',   'Xe', '4f3 6s2'),
    ('Nd', 'Neodymium',    '钕',   'Xe', '4f4 6s2'),
    ('Pm', 'Promethium',   '钷',   'Xe', '4f5 6s2'),
    ('Sm', 'Samarium',     '钐',   'Xe', '4f6 6s2'),
    ('Eu', 'Europium',     '铕',   'Xe', '4f7 6s2'),
    ('Gd', 'Gadolinium',   '钆',   'Xe', '4f7 5d1 6s2'),
    ('Tb', 'Terbium',      '铽',   'Xe', '4f9 6s2'),
    ('Dy', 'Dysprosium',   '镝',   'Xe', '4f10 6s2'),
    ('Ho', 'Holmium',      '钬',   'Xe', '4f11 6s2'),
    ('Er', 'Erbium',       '铒',   'Xe', '4f12 6s2'),
    ('Tm', 'Thulium',      '铥',   'Xe', '4f13 6s2'),
    ('Yb', 'Ytterbium',    '镱',   'Xe', '4f14 6s2'),
    ('Lu', 'Lutetium',     '镥',   'Xe', '4f14 5d1 6s2'),
    ('Hf', 'Hafnium',      '铪',   'Xe', '4f14 5d2 6s2'),
    ('Ta', 'Tantalum',     '钽',   'Xe', '4f14 5d3 6s2'),
    ('W',  'Tungsten',     '钨',   'Xe', '4f14 5d4 6s2'),
    ('Re', 'Rhenium',      '铼',   'Xe', '4f14 5d5 6s2'),
    ('Os', 'Osmium',       '锇',   'Xe', '4f14 5d6 6s2'),
    ('Ir', 'Iridium',      '铱',   'Xe', '4f14 5d7 6s2'),
    ('Pt', 'Platinum',     '铂',   'Xe', '4f14 5d9 6s1'),
    ('Au', 'Gold',         '金',   'Xe', '4f14 5d10 6s1'),
    ('Hg', 'Mercury',      '汞',   'Xe', '4f14 5d10 6s2'),
    ('Tl', 'Thallium',     '铊',   'Xe', '4f14 5d10 6s2 6p1'),
    ('Pb', 'Lead',         '铅',   'Xe', '4f14 5d10 6s2 6p2'),
    ('Bi', 'Bismuth',      '铋',   'Xe', '4f14 5d10 6s2 6p3'),
    ('Po', 'Polonium',     '钋',   'Xe', '4f14 5d10 6s2 6p4'),
    ('At', 'Astatine',     '砹',   'Xe', '4f14 5d10 6s2 6p5'),
    ('Rn', 'Radon',        '氡',   'Xe', '4f14 5d10 6s2 6p6'),
    ('Fr', 'Francium',     '钫',   'Rn', '7s1'),
    ('Ra', 'Radium',       '镭',   'Rn', '7s2'),
    ('Ac', 'Actinium',     '锕',   'Rn', '6d1 7s2'),
    ('Th', 'Thorium',      '钍',   'Rn', '6d2 7s2'),
    ('Pa', 'Protactinium', '镤',   'Rn', '5f2 6d1 7s2'),
    ('U',  'Uranium',      '铀',   'Rn', '5f3 6d1 7s2'),
    ('Np', 'Neptunium',    '镎',   'Rn', '5f4 6d1 7s2'),
    ('Pu', 'Plutonium',    '钚',   'Rn', '5f6 7s2'),
    ('Am', 'Americium',    '镅',   'Rn', '5f7 7s2'),
    ('Cm', 'Curium',       '锔',   'Rn', '5f7 6d1 7s2'),
    ('Bk', 'Berkelium',    '锫',   'Rn', '5f9 7s2'),
    ('Cf', 'Californium',  '锎',   'Rn', '5f10 7s2'),
    ('Es', 'Einsteinium',  '锿',   'Rn', '5f11 7s2'),
    ('Fm', 'Fermium',      '镄',   'Rn', '5f12 7s2'),
    ('Md', 'Mendelevium',  '钔',   'Rn', '5f13 7s2'),
    ('No', 'Nobelium',     '诺',   'Rn', '5f14 7s2'),
    ('Lr', 'Lawrencium',   '铹',   'Rn', '5f14 7s2 7p1'),
    ('Rf', 'Rutherfordium','鑪',   'Rn', '5f14 6d2 7s2'),
    ('Db', 'Dubnium',      '𨧀',   'Rn', '5f14 6d3 7s2'),
    ('Sg', 'Seaborgium',   '𨭎',   'Rn', '5f14 6d4 7s2'),
    ('Bh', 'Bohrium',      '𨨏',   'Rn', '5f14 6d5 7s2'),
    ('Hs', 'Hassium',      '𨭆',   'Rn', '5f14 6d6 7s2'),
    ('Mt', 'Meitnerium',   '鿏',   'Rn', '5f14 6d7 7s2'),
    ('Ds', 'Darmstadtium', '𫟼',   'Rn', '5f14 6d8 7s2'),
    ('Rg', 'Roentgenium',  '𫟹',   'Rn', '5f14 6d9 7s2'),
    ('Cn', 'Copernicium',  '鎶',   'Rn', '5f14 6d10 7s2'),
    ('Nh', 'Nihonium',     '鉨',   'Rn', '5f14 6d10 7s2 7p1'),
    ('Fl', 'Flerovium',    '𫓧',   'Rn', '5f14 6d10 7s2 7p2'),
    ('Mc', 'Moscovium',    '镆',   'Rn', '5f14 6d10 7s2 7p3'),
    ('Lv', 'Livermorium',  '𫟷',   'Rn', '5f14 6d10 7s2 7p4'),
    ('Ts', 'Tennessine',   '鿬',   'Rn', '5f14 6d10 7s2 7p5'),
    ('Og', 'Oganesson',    '鿫',   'Rn', '5f14 6d10 7s2 7p6'),
]

_N_ELEMENTS = len(ELEMENTS)

def parse_config(text):
    """'3d5 4s1' -> {(3,2):5, (4,0):1}，键为 (n, l)。"""
    config = {}
    for token in text.split():
        n = int(token[0])
        l = SUBSHELL_LETTERS.index(token[1])
        count = int(token[2:]) if len(token) > 2 else 1
        config[(n, l)] = config.get((n, l), 0) + count
    return config


def subshell_str(n, l, count):
    return f'{n}{SUBSHELL_LETTERS[l]}{str(count).translate(_SUP)}'


def capacity(l):
    return 2 * (2 * l + 1)


def compute_terms(subshells):
    """微观态枚举法求谱项。

    subshells: [(l, count)]，只含未满亚层。
    返回 Counter{(mult, L): 出现次数}，mult = 2S+1。
    """
    if not subshells:
        return Counter({(1, 0): 1})  # 闭壳层 -> ¹S

    options = []
    for l, k in subshells:
        states = [(ml, ms) for ml in range(-l, l + 1) for ms in (1, -1)]
        options.append(list(combinations(states, k)))

    # counts[(ML, 2MS)] = 微观态数（ms 用 ±1 表示，避免浮点）
    counts = Counter()
    for combo in product(*options):
        ml_sum = 0
        ms_sum = 0
        for group in combo:
            for ml, ms in group:
                ml_sum += ml
                ms_sum += ms
        counts[(ml_sum, ms_sum)] += 1

    terms = Counter()
    total = sum(counts.values())
    while total > 0:
        # 剩余盒中 2MS 最大、其中 ML 最大者给出一个谱项 ^(2S+1)L
        ml_max, ms_max = max((k for k, v in counts.items() if v > 0),
                             key=lambda k: (k[1], k[0]))
        m = counts[(ml_max, ms_max)]
        L = ml_max
        terms[(ms_max + 1, L)] += m
        for ml in range(-L, L + 1):
            for ms in range(-ms_max, ms_max + 1, 2):
                counts[(ml, ms)] -= m
        total -= m * (2 * L + 1) * (ms_max + 1)
    return terms


def expand_terms(subshells):
    """返回按洪特规则排序的 [((mult, L, 2J), 出现次数)]，首项为基态。"""
    terms = compute_terms(subshells)
    n_open = sum(k for _, k in subshells)
    cap_open = sum(capacity(l) for l, _ in subshells)
    more_than_half = n_open * 2 > cap_open

    result = []
    for (mult, L), m in terms.items():
        s2 = mult - 1          # 2S
        l2 = 2 * L             # 2L
        for j2 in range(abs(l2 - s2), l2 + s2 + 1, 2):
            result.append(((mult, L, j2), m))
    # 洪特规则：S 大者优先，其次 L 大者；第三规则决定 J 次序
    result.sort(key=lambda t: (-t[0][0], -t[0][1],
                               -t[0][2] if more_than_half else t[0][2]))
    return result


def term_symbol(term):
    """(mult, L, 2J) -> '³P₂' 形式的字符串。"""
    mult, L, j2 = term
    j_str = str(j2 // 2) if j2 % 2 == 0 else f'{j2}/2'
    return str(mult).translate(_SUP) + TERM_LETTERS[L] + j_str.translate(_SUB)


def lande_g(term):
    """朗德 g 因子；J=0 时无定义，返回 None。"""
    mult, L, j2 = term
    J = j2 / 2
    if J == 0:
        return None
    S = (mult - 1) / 2
    return 1 + (J * (J + 1) + S * (S + 1) - L * (L + 1)) / (2 * J * (J + 1))


def m1_transitions(term_list):
    """同组态内 M1 允许跃迁：ΔS=0，ΔL=0，|ΔJ|≤1，禁止 J=0→0。

    term_list: expand_terms 的返回值，取其中不重复的谱项。
    返回 [(term1, term2)]，按 J 从高到低方向给出。
    """
    unique = []
    seen = set()
    for term, _ in term_list:
        if term not in seen:
            seen.add(term)
            unique.append(term)
    groups = {}
    for term in unique:
        groups.setdefault((term[0], term[1]), []).append(term)
    pairs = []
    for group in groups.values():
        group.sort(key=lambda t: -t[2])
        for i, t1 in enumerate(group):
            for t2 in group[i + 1:]:
                if t1[2] - t2[2] <= 2 and not (t1[2] == 0 and t2[2] == 0):
                    pairs.append((t1, t2))
    return pairs


class Atom:
    """某元素的原子/离子，支持逐级电离与谱项计算。"""

    def __init__(self, order):
        if not 1 <= order <= _N_ELEMENTS:
            raise ValueError(f'原子序数必须在 1~{_N_ELEMENTS} 之间')
        self.order = order
        self.symbol, self.name_en, self.name_cn, core, valence = ELEMENTS[order - 1]
        self._neutral_config = parse_config(_NOBLE_CONFIGS.get(core, ''))
        for key, cnt in parse_config(valence).items():
            self._neutral_config[key] = self._neutral_config.get(key, 0) + cnt
        total = sum(self._neutral_config.values())
        if total != order:
            raise ValueError(f'{self.symbol}: 组态电子数 {total} != 原子序数 {order}')
        self.reset()

    def reset(self):
        self.config = dict(self._neutral_config)
        self.charge = 0
        self._terms_cache = None

    @property
    def n_electrons(self):
        return self.order - self.charge

    def ionize(self, n=1):
        """电离 n 个电子：先失去 n 最大者，同 n 时先失去 l 最大者（如 6p 先于 6s、4s 先于 3d）。"""
        removed = 0
        for _ in range(n):
            if not self.config:
                break
            key = max(self.config, key=lambda k: (k[0], k[1]))
            self.config[key] -= 1
            if self.config[key] == 0:
                del self.config[key]
            self.charge += 1
            removed += 1
        self._terms_cache = None
        return removed

    def open_subshells(self):
        """未满亚层 [(n, l, count)]，按 (n, l) 升序。"""
        return [(n, l, cnt) for (n, l), cnt in sorted(self.config.items())
                if cnt < capacity(l)]

    def config_string(self):
        if not self.config:
            return ''
        return ' '.join(subshell_str(n, l, cnt)
                        for (n, l), cnt in sorted(self.config.items()))

    def open_string(self):
        shells = self.open_subshells()
        if not shells:
            return ''
        return ' '.join(subshell_str(n, l, cnt) for n, l, cnt in shells)

    def ion_string(self):
        if self.charge == 0:
            return self.symbol
        sign = '+' if self.charge > 0 else '−'
        mag = '' if abs(self.charge) == 1 else str(abs(self.charge))
        return self.symbol + (mag + sign).translate(_SUP)

    def terms(self):
        """洪特排序的谱项列表 [((mult, L, 2J), 次数)]，首项为基态。"""
        if self._terms_cache is None:
            subshells = [(l, cnt) for _, l, cnt in self.open_subshells()]
            self._terms_cache = expand_terms(subshells)
        return self._terms_cache


def _self_test():
    n_ok = 0

    def ok(cond, msg):
        nonlocal n_ok
        print(f"[{'OK' if cond else 'FAIL'}] {msg}")
        if not cond:
            raise AssertionError(msg)
        n_ok += 1

    known = {
        1: '²S₁/₂',    # H
        6: '³P₀',      # C
        24: '⁷S₃',     # Cr
        26: '⁵D₄',     # Fe
        64: '⁹D₂',     # Gd
        10: '¹S₀',     # Ne（闭壳层）
        47: '²S₁/₂',   # Ag [Kr]4d¹⁰5s¹
    }
    for z, expected in known.items():
        atom = Atom(z)
        got = term_symbol(atom.terms()[0][0])
        ok(got == expected,
           f'Z={z:3d} {atom.symbol:2s} 基态 {got}（期望 {expected}）')
    fe = Atom(26)
    fe.ionize(2)
    ok(term_symbol(fe.terms()[0][0]) == '⁵D₄',
       f'Fe²⁺ 组态: {fe.config_string()}，基态 '
       f'{term_symbol(fe.terms()[0][0])}（期望 3d⁶ → ⁵D₄）')
    print(f'ATOMIC_SELFTEST_OK {n_ok}')


if __name__ == '__main__':
    _self_test()
