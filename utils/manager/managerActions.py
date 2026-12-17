"""managerActions — Manager GUI 操作混入：运行、进程、结构、文档与导出。"""
import pathlib
import threading
from tkinter import messagebox, filedialog

from managerSettings import save_language
import manager as mg


class AppActions:
    # ---------------- 运行 ----------------
    def run_test(self):
        if self.busy or not self.cur:
            return
        t = mg.BY_NAME[self.cur]
        self._clear()
        self._set_busy('busy_test', name=t['name'])
        self._emit(self.tr('test_command', core=t['core'],
                           dir=t['dir'] or self.tr('root_group')))

        def work():
            try:
                p = mg.spawn(t, 'test', self.executable)
                for line in p.stdout:
                    self.q.put(('line', line))
                rc = p.wait()
                self.q.put(('line', self.tr('exit_code', code=rc)))
                self.q.put(('done', ('test_done', {
                    'name': t['name'], 'result': 'passed' if rc == 0 else 'failed',
                    'code': rc})))
            except Exception as exc:
                self.q.put(('line', f'{exc}\n'))
                self.q.put(('done', ('test_done', {
                    'name': t['name'], 'result': 'failed', 'code': -1})))
        threading.Thread(target=work, daemon=True).start()

    def run_all(self):
        if self.busy:
            return
        self._clear()
        self._set_busy('all_busy')

        def work():
            npass = 0
            try:
                for t in mg.TOOLS:
                    self.q.put(('line', f'>>> {t["dir"] + "/" if t["dir"] else ""}'
                                f'{t["core"]}\n'))
                    p = mg.spawn(t, 'test', self.executable)
                    out, _ = p.communicate()
                    tail = [ln for ln in out.splitlines() if ln.strip()]
                    self.q.put(('line', (tail[-1] if tail else self.tr('no_output'))
                                + '\n'))
                    if p.returncode == 0:
                        npass += 1
                    else:
                        self.q.put(('line', out))
            except Exception as exc:
                self.q.put(('line', f'{exc}\n'))
            self.q.put(('done', ('all_done', {
                'passed': npass, 'total': len(mg.TOOLS)})))
        threading.Thread(target=work, daemon=True).start()

    def launch_gui(self):
        if not self.cur:
            return
        t = mg.BY_NAME[self.cur]
        mg.spawn(t, 'gui', self.executable)
        self._set_status('gui_started', view=t['view'])

    # ---------------- 进程管理 ----------------
    def _proc_label(self, e):
        kind = self.tr(f'proc_kind_{e["kind"]}')
        return f"{e['name']} [{kind}] pid{e['popen'].pid}"

    def _update_procs(self):
        live = mg.running()
        selected = self._proc_by_label.get(self.cmb_proc.get())
        selected_pid = selected['popen'].pid if selected else None
        labels = [self._proc_label(e) for e in live]
        self._proc_by_label = dict(zip(labels, live))
        self.cmb_proc['values'] = labels
        restored = next((label for label, e in self._proc_by_label.items()
                         if e['popen'].pid == selected_pid), None)
        if restored is not None:
            self.cmb_proc.set(restored)
        elif self.cmb_proc.get() not in labels:
            self.cmb_proc.set('')
        self.root.after(500, self._update_procs)

    def kill_selected(self):
        label = self.cmb_proc.get()
        e = self._proc_by_label.get(label)
        if e is None:
            self._set_status('proc_none_selected')
            return
        pid = mg.kill(e)
        self._emit(self.tr('proc_killed', label=label))
        self._set_status('proc_kill_done', pid=pid)
        self.cmb_proc.set('')

    def kill_all_procs(self):
        live = mg.running()
        if not live:
            self._set_status('proc_none_running')
            return
        if not messagebox.askyesno(
                self.tr('close_all_title'),
                self.tr('close_all_prompt', count=len(live)),
                parent=self.root):
            return
        n = mg.kill_all()
        self._emit(self.tr('proc_all_closed', count=n))
        self._set_status('proc_close_all_done', count=n)
        self.cmb_proc.set('')

    # ---------------- 文件结构 ----------------
    def restructure(self, nested):
        if self.busy:
            return
        mode = self.tr('mode_nested' if nested else 'mode_flat')
        if not messagebox.askyesno(
                self.tr('restructure_title'),
                self.tr('restructure_prompt', mode=mode), parent=self.root):
            return
        try:
            moved = mg.restructure_all(nested)
        except Exception as e:
            messagebox.showerror(self.tr('restructure_failed'), str(e),
                                 parent=self.root)
            return
        self._build_tree(select=self._selected_token())
        self._select()
        moved_text = ''.join(f'       {n}\n' for n in moved)
        self._emit(self.tr('structure_done', mode=mode, count=len(moved),
                           moved=moved_text))
        self._set_status('structure_status', count=len(moved))

    # ---------------- 进入文件夹 / 关闭 ----------------
    def open_folder(self):
        if self.cur_exp:
            p = pathlib.Path(self.cur_exp['path'])
            d = p if self.cur_exp['kind'] == 'bundle' else p.parent
        elif self.cur:
            d = mg.tool_dir(mg.BY_NAME[self.cur])
        else:
            return
        mg.reveal(d)
        self._set_status('open_explorer', path=d)

    def on_close(self):
        errors = []
        try:
            save_language(self.language)
        except OSError as exc:
            errors.append(f"{self.tr('config_write_failed')}: {exc}")
        try:
            mg.prune_exports()
            mg.save_exports()
        except OSError as exc:
            errors.append(f"{self.tr('exports_write_failed')}: {exc}")
        try:
            mg.sync_readme()
        except OSError as exc:
            errors.append(f"{self.tr('readme_write_failed')}: {exc}")
        if errors:
            messagebox.showerror(self.tr('save_failed'), '\n'.join(errors),
                                 parent=self.root)
        self.root.destroy()

    # ---------------- 文档与输出 ----------------
    def preview_doc(self):
        if not self.cur:
            return
        t = mg.BY_NAME[self.cur]
        try:
            content = mg.readme_text(t) if t['readme'] else self.tr(
                'no_readme', name=t['name'])
        except (OSError, UnicodeError) as exc:
            messagebox.showerror(self.tr('doc_read_failed_title'), str(exc),
                                 parent=self.root)
            return
        self._clear()
        self._emit(content)
        self._set_status('doc_previewed', name=t['name'])

    def view_doc(self):
        if not self.cur:
            return
        t = mg.BY_NAME[self.cur]
        if not t['readme']:
            self.preview_doc()
            return
        try:
            path = mg.open_readme(t)
        except OSError as exc:
            messagebox.showerror(self.tr('doc_open_failed_title'), str(exc),
                                 parent=self.root)
            return
        self._set_status('doc_opened', path=path)

    def view_tool_info(self):
        if not self.cur:
            return
        t = mg.BY_NAME[self.cur]
        self._clear()
        self._emit(self._tool_detail_text(self.cur) + '\n')
        self.txt.yview_moveto(0)
        self._set_status('tool_info_viewed', name=t['name'])

    def view_code_stats(self):
        if not self.cur:
            return
        t = mg.BY_NAME[self.cur]
        try:
            report = mg.code_stats_text(t, self.language)
        except (OSError, UnicodeError) as exc:
            messagebox.showerror(self.tr('export_failed'), str(exc),
                                 parent=self.root)
            return
        self._clear()
        self._emit(report)
        self.txt.yview_moveto(0)
        self._set_status('code_stats_viewed', name=t['name'])

    def view_global_code_stats(self):
        try:
            report = mg.all_code_stats_text(language=self.language)
        except (OSError, UnicodeError) as exc:
            messagebox.showerror(self.tr('export_failed'), str(exc),
                                 parent=self.root)
            return
        self._clear()
        self._emit(report)
        self.txt.yview_moveto(0)
        self._set_status('global_stats_viewed')

    # ---------------- 导出 ----------------
    def export_single(self):
        if not self.cur:
            return
        t = mg.BY_NAME[self.cur]
        dest = filedialog.asksaveasfilename(
            title=self.tr('export_single_title'), defaultextension='.py',
            initialfile=f'{t["name"]}_standalone.py',
            filetypes=[(self.tr('python_file'), '*.py')], parent=self.root)
        if not dest:
            return
        try:
            f = mg.export_single(t, dest)
        except Exception as e:
            messagebox.showerror(self.tr('export_failed'), str(e),
                                 parent=self.root)
            return
        self._emit(self.tr('export_single_log', path=f,
                           modules=', '.join(mg.deps(t))))
        self._set_status('exported', name=f.name)
        mg.record_export(t['name'], 'single', f)
        self._build_tree(select=self._selected_token())
        self._select()

    def export_bundle(self):
        if not self.cur:
            return
        t = mg.BY_NAME[self.cur]
        d = filedialog.askdirectory(title=self.tr('choose_export_dir'),
                                    parent=self.root)
        if not d:
            return
        dest = pathlib.Path(d) / f'{t["name"]}_bundle'
        try:
            b = mg.export_bundle(t, dest)
        except Exception as e:
            messagebox.showerror(self.tr('export_failed'), str(e),
                                 parent=self.root)
            return
        self._emit(self.tr('export_bundle_log', path=b,
                           files=', '.join(p.name for p in b.iterdir())))
        self._set_status('exported_bundle', name=b.name)
        mg.record_export(t['name'], 'bundle', b)
        self._build_tree(select=self._selected_token())
        self._select()

    # ---------------- 打包 exe ----------------
    def _check_exe_env(self):
        if mg.exe_ready(self.executable):
            return True
        messagebox.showwarning(
            self.tr('pyinstaller_missing_title'),
            self.tr('pyinstaller_missing'), parent=self.root)
        return False

    def build_exe(self):
        if self.busy or not self.cur:
            return
        if not self._check_exe_env():
            return
        t = mg.BY_NAME[self.cur]
        out = filedialog.askdirectory(title=self.tr('choose_exe_dir'),
                                      parent=self.root)
        if not out:
            return
        out = pathlib.Path(out)
        self._clear()
        self._set_busy('exe_busy', name=t['name'])
        self._emit(self.tr('exe_command', name=t['name'], out=out))

        def work():
            try:
                p = mg.spawn_exe(t, out, self.executable)
                for line in p.stdout:
                    self.q.put(('line', line))
                rc = p.wait()
                exe = mg.exe_path(t['name'], out)
                if rc == 0 and exe.exists():
                    self.q.put(('line', self.tr('exe_complete', path=exe)))
                    mg.record_export(t['name'], 'exe', exe)
                    self.q.put(('rebuild_tree', None))
                    self.q.put(('done', ('exe_done', {'name': t['name']})))
                else:
                    self.q.put(('line', self.tr('exit_code', code=rc)))
                    self.q.put(('done', ('exe_failed', {
                        'name': t['name'], 'code': rc})))
            except Exception as exc:
                self.q.put(('line', f'{exc}\n'))
                self.q.put(('done', ('exe_failed', {
                    'name': t['name'], 'code': -1})))
        threading.Thread(target=work, daemon=True).start()

    def build_exe_all(self):
        if self.busy:
            return
        if not self._check_exe_env():
            return
        out = filedialog.askdirectory(title=self.tr('choose_batch_exe_dir'),
                                      parent=self.root)
        if not out:
            return
        out = pathlib.Path(out)
        self._clear()
        self._set_busy('batch_busy')
        self._emit(self.tr('batch_command', count=len(mg.TOOLS), out=out))

        def work():
            nok = 0
            try:
                for t in mg.TOOLS:
                    self.q.put(('line', self.tr('batch_item', name=t['name'])))
                    p = mg.spawn_exe(t, out, self.executable)
                    p.communicate()
                    exe = mg.exe_path(t['name'], out)
                    if p.returncode == 0 and exe.exists():
                        nok += 1
                        mg.record_export(t['name'], 'exe', exe)
                        self.q.put(('line', self.tr('batch_ok', name=exe.name)))
                    else:
                        self.q.put(('line', self.tr(
                            'batch_fail', code=p.returncode)))
            except Exception as exc:
                self.q.put(('line', f'{exc}\n'))
            self.q.put(('rebuild_tree', None))
            self.q.put(('done', ('batch_done', {
                'ok': nok, 'total': len(mg.TOOLS)})))
        threading.Thread(target=work, daemon=True).start()
