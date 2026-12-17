"""元素周期表与原子态查看器（tkinter 版）。

主窗口：118 元素周期表，按 s/p/d/f 区与稀有气体着色。
点击元素弹出详情窗口：电子组态、洪特排序的原子态（谱项）、
基态朗德 g 因子、同组态内 M1 允许跃迁，并支持逐级电离。
"""
import pathlib
import sys
import tkinter as tk
from tkinter import scrolledtext

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / 'utils' / 'kits'))
from uiKit import apply_theme, FONT_UI, COLOR_BG, COLOR_TEXT

import atomic

COLOR_S = '#FFE0B2'   # s 区
COLOR_P = '#C8E6C9'   # p 区
COLOR_D = '#BBDEFB'   # d 区（过渡金属）
COLOR_F = '#E1BEE7'   # f 区（镧系/锕系）
COLOR_NOBLE = '#B2EBF2'

NOBLE_GASES = {2, 10, 18, 36, 54, 86, 118}

def block_color(z, row, col):
    if z in NOBLE_GASES:
        return COLOR_NOBLE
    if row >= 8:
        return COLOR_F
    if col <= 1:
        return COLOR_S
    if col <= 11:
        return COLOR_D
    return COLOR_P

# 周期表格位：z -> (row, col)，row 7 为空行，8/9 为镧系/锕系
def grid_pos(z):
    if z <= 2:
        return (0, 0 if z == 1 else 17)
    if z <= 18:
        p, i = divmod(z - 3, 8)
        return (p + 1, i if i < 2 else i + 10)
    if z <= 56:
        p, i = divmod(z - 19, 18)
        return (p + 3, i)
    if z <= 71:
        return (8, z - 57 + 3)
    if z <= 86:
        return (5, z - 72 + 3)
    if z <= 88:
        return (6, z - 87)
    if z <= 103:
        return (9, z - 89 + 3)
    return (6, z - 104 + 3)

class AtomWindow(tk.Toplevel):
    """单个元素的原子态详情窗口。"""

    MAX_TRANS_LINES = 200

    def __init__(self, master, order):
        super().__init__(master)
        apply_theme(self)
        self.order = order
        self.atom = atomic.Atom(order)
        self.title(f'{self.atom.symbol} {self.atom.name_cn} — 原子态分析')
        self.resizable(False, False)

        left = tk.Frame(self, bg=COLOR_BG, padx=14, pady=10)
        left.pack(side=tk.LEFT, fill=tk.Y)

        row, col = grid_pos(order)
        tile_bg = block_color(order, row, col)
        tile = tk.Frame(left, bg=tile_bg, bd=1, relief=tk.SOLID,
                        padx=12, pady=8)
        tile.pack(pady=(4, 10))
        self.lbl_symbol = tk.Label(tile, bg=tile_bg, fg=COLOR_TEXT,
                                   font=(FONT_UI, 30, 'bold'))
        self.lbl_symbol.pack()
        self.lbl_name = tk.Label(tile, bg=tile_bg, fg=COLOR_TEXT,
                                 font=(FONT_UI, 10))
        self.lbl_name.pack()
        self.lbl_z = tk.Label(left, bg=COLOR_BG, fg='#505050',
                              font=(FONT_UI, 9))
        self.lbl_z.pack(pady=(0, 8))

        self.lbl_ion = tk.Label(left, bg=COLOR_BG, fg=COLOR_TEXT,
                                font=(FONT_UI, 13, 'bold'))
        self.lbl_ion.pack(pady=(0, 10))

        self.btn_ionize = tk.Button(left, text='电离（−1 e⁻）', width=14,
                                    font=(FONT_UI, 10),
                                    command=self.do_ionize)
        self.btn_ionize.pack(pady=3)
        tk.Button(left, text='重置为中性', width=14, font=(FONT_UI, 10),
                  command=self.do_reset).pack(pady=3)

        self.txt = scrolledtext.ScrolledText(
            self, width=52, height=30, font=(FONT_UI, 10),
            state=tk.DISABLED, wrap=tk.NONE, bg='#FFFFFF', fg=COLOR_TEXT)
        self.txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True,
                      padx=(0, 10), pady=10)

        self.refresh()

    def do_ionize(self):
        self.atom.ionize()
        self.refresh()

    def do_reset(self):
        self.atom.reset()
        self.refresh()

    def refresh(self):
        a = self.atom
        self.lbl_symbol.config(text=a.ion_string())
        self.lbl_name.config(text=f'{a.name_cn} · {a.name_en}')
        self.lbl_z.config(text=f'原子序数 {a.order}    电子数 {a.n_electrons}')
        charge_text = '中性' if a.charge == 0 else f'+{a.charge} 价离子'
        self.lbl_ion.config(text=charge_text)
        self.btn_ionize.config(state=tk.NORMAL if a.config
                               else tk.DISABLED)

        lines = []
        lines.append(f'电子组态：{a.config_string() or "（无电子）"}')
        open_str = a.open_string()
        lines.append(f'未满亚层：{open_str or "无（闭壳层）"}')
        lines.append('')

        if a.n_electrons == 0:
            lines.append('原子态：无（已完全电离）')
        else:
            terms = a.terms()
            lines.append(f'原子态（洪特规则排序，×N 为出现次数，'
                         f'共 {len(terms)} 个）：')
            for i, (term, mult) in enumerate(terms):
                mark = '  ← 基态' if i == 0 else ''
                extra = ''
                if i == 0:
                    g = atomic.lande_g(term)
                    if g is not None:
                        extra = f'，g = {g:.3f}'
                lines.append(f'  {atomic.term_symbol(term)} ×{mult}'
                             f'{extra}{mark}')

            trans = atomic.m1_transitions(terms)
            lines.append('')
            lines.append(f'同组态内 M1 允许跃迁（ΔS=0，ΔL=0，|ΔJ|≤1，'
                         f'共 {len(trans)} 条）：')
            for t1, t2 in trans[:self.MAX_TRANS_LINES]:
                lines.append(f'  {atomic.term_symbol(t1)} → '
                             f'{atomic.term_symbol(t2)}')
            if len(trans) > self.MAX_TRANS_LINES:
                lines.append(f'  … 其余 {len(trans) - self.MAX_TRANS_LINES} '
                             f'条从略')

        self.txt.config(state=tk.NORMAL)
        self.txt.delete('1.0', tk.END)
        self.txt.insert(tk.END, '\n'.join(lines))
        self.txt.config(state=tk.DISABLED)

class PeriodicTableApp:
    def __init__(self, root):
        apply_theme(root)
        self.root = root
        root.title('元素周期表 — 原子态查看器')

        self.windows = {}
        self.buttons = []

        table = tk.Frame(root, bg=COLOR_BG, padx=8, pady=8)
        table.pack()

        for z in range(1, 119):
            row, col = grid_pos(z)
            sym, name_en, name_cn, _, _ = atomic.ELEMENTS[z - 1]
            bg = block_color(z, row, col)
            btn = tk.Button(
                table,
                text=f'{z}\n{sym}\n{name_cn}',
                font=(FONT_UI, 8),
                bg=bg, fg=COLOR_TEXT,
                activebackground=bg, activeforeground=COLOR_TEXT,
                relief=tk.FLAT, bd=0, width=5,
                command=lambda z=z: self.open_atom(z))
            btn.grid(row=row, column=col, padx=1, pady=1,
                     sticky='nsew', ipadx=2, ipady=2)
            self.buttons.append(btn)

        # 主表中 f 区占位提示
        for row, label in ((5, 'La–Lu'), (6, 'Ac–Lr')):
            tk.Label(table, text=label, bg=COLOR_F, fg='#5A3A66',
                     font=(FONT_UI, 8)).grid(
                row=row, column=2, padx=1, pady=1, sticky='nsew')
        for col in range(18):
            table.columnconfigure(col, weight=1, uniform='cell')
        table.rowconfigure(7, minsize=14)  # 主表与 f 区之间的空行

        legend = tk.Frame(root, bg=COLOR_BG, pady=6)
        legend.pack()
        for label, color in (('s 区', COLOR_S), ('d 区', COLOR_D),
                             ('p 区', COLOR_P), ('f 区', COLOR_F),
                             ('稀有气体', COLOR_NOBLE)):
            chip = tk.Frame(legend, bg=color, width=16, height=16,
                            bd=1, relief=tk.SOLID)
            chip.pack(side=tk.LEFT, padx=(10, 3))
            tk.Label(legend, text=label, bg=COLOR_BG, fg=COLOR_TEXT,
                     font=(FONT_UI, 9)).pack(side=tk.LEFT)

    def open_atom(self, order):
        win = self.windows.get(order)
        if win is not None and win.winfo_exists():
            win.lift()
            return
        win = AtomWindow(self.root, order)
        self.windows[order] = win

def main():
    root = tk.Tk()
    PeriodicTableApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
