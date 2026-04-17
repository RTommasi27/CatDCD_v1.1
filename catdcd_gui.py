"""
CatDCD GUI – two-step DCD processing:
  Step 1  catdcd  – concatenate DCD files (fast, no topology needed)
  Step 2  VMD     – filter atoms by selection / remove solvent (optional)
                    also writes a matching PSF for the filtered trajectory
"""

import json
import os
import platform
import subprocess
import shutil
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

_OS = platform.system()

# ---------------------------------------------------------------------------
# Color palette – dark gray background, blue buttons
# ---------------------------------------------------------------------------
BG       = '#2b2b2b'
FG       = '#dce4ee'
BG_IN    = '#3d3f41'
BTN_BG   = '#1f6aa5'
BTN_FG   = '#ffffff'
BTN_HOV  = '#144870'
BTN_DIS  = '#505050'
LOG_BG   = '#1a1a1a'
LOG_FG   = '#dce4ee'

PAD       = 8
FONT      = ('Arial', 10)
FONT_BOLD = ('Arial', 10, 'bold')
FONT_MONO = ('Courier', 9)
FONT_HINT = ('Arial', 8)


# ---------------------------------------------------------------------------
# Persistent recent paths  (~/.catdcd_gui.json)
# ---------------------------------------------------------------------------
_RECENT_FILE = Path.home() / '.catdcd_gui.json'
_MAX_RECENT  = 8


class RecentPaths:
    def __init__(self):
        self._data: dict[str, list[str]] = {}
        try:
            with open(_RECENT_FILE) as f:
                self._data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            pass

    def _save(self):
        try:
            with open(_RECENT_FILE, 'w') as f:
                json.dump(self._data, f, indent=2)
        except OSError:
            pass

    def add(self, key: str, path: str):
        lst = self._data.setdefault(key, [])
        if path in lst:
            lst.remove(path)
        lst.insert(0, path)
        self._data[key] = lst[:_MAX_RECENT]
        self._save()

    def get(self, key: str) -> list[str]:
        return self._data.get(key, [])


_recent = RecentPaths()


# ---------------------------------------------------------------------------
# Rounded-corner button (Canvas-based, no border)
# ---------------------------------------------------------------------------
class RoundedButton(tk.Canvas):
    _RADIUS = 8
    _HEIGHT = 30

    def __init__(self, parent, text='', command=None, width=None, state='normal'):
        px_width = width if width else max(80, len(text) * 8 + 24)
        super().__init__(
            parent, width=px_width, height=self._HEIGHT,
            bg=BG, highlightthickness=0, bd=0, cursor='hand2',
        )
        self._text    = text
        self._command = command
        self._state   = state
        self._px_w    = px_width
        self._draw()
        self.bind('<Button-1>', lambda _: self._on_click())
        self.bind('<Enter>',    lambda _: self._draw(hover=True))
        self.bind('<Leave>',    lambda _: self._draw(hover=False))

    def _draw(self, hover=False):
        self.delete('all')
        if self._state == 'disabled':
            fill, fg = BTN_DIS, '#888888'
        elif hover:
            fill, fg = BTN_HOV, BTN_FG
        else:
            fill, fg = BTN_BG, BTN_FG
        r, w, h = self._RADIUS, self._px_w, self._HEIGHT
        self.create_rectangle(r,   0, w-r, h,   fill=fill, outline=fill)
        self.create_rectangle(0,   r, w,   h-r, fill=fill, outline=fill)
        self.create_arc(0,     0,     2*r, 2*r, start= 90, extent=90, fill=fill, outline=fill)
        self.create_arc(w-2*r, 0,     w,   2*r, start=  0, extent=90, fill=fill, outline=fill)
        self.create_arc(0,     h-2*r, 2*r, h,   start=180, extent=90, fill=fill, outline=fill)
        self.create_arc(w-2*r, h-2*r, w,   h,   start=270, extent=90, fill=fill, outline=fill)
        self.create_text(w // 2, h // 2, text=self._text, fill=fg, font=FONT)

    def _on_click(self):
        if self._command and self._state != 'disabled':
            self._command()

    def configure(self, **kw):
        if 'state' in kw:
            self._state = kw['state']
        if 'bg' in kw:
            self._fill = kw['bg']
        self._draw()

    config = configure


# ---------------------------------------------------------------------------
# Widget helpers
# ---------------------------------------------------------------------------
def _btn(parent, text, command, width=None):
    return RoundedButton(parent, text=text, command=command, width=width)


def _recent_btn(parent, key: str, var: tk.StringVar) -> RoundedButton:
    """Dropdown button that populates var with a previously used path."""
    def _show():
        menu = tk.Menu(parent, tearoff=0, bg=BG_IN, fg=FG,
                       activebackground=BTN_BG, activeforeground=BTN_FG,
                       font=FONT)
        items = _recent.get(key)
        if items:
            for item in items:
                menu.add_command(label=item, command=lambda p=item: var.set(p))
        else:
            menu.add_command(label='(no recent items)', state='disabled')
        btn.update_idletasks()
        menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())

    btn = _btn(parent, 'Recent ▾', _show)
    return btn


def _lbl(parent, text):
    return tk.Label(parent, text=text, bg=BG, fg=FG, font=FONT, anchor='w')


def _entry(parent, textvariable=None, width=30):
    kw = dict(bg=BG_IN, fg=FG, relief='solid', bd=1,
              insertbackground=FG, font=FONT, width=width)
    if textvariable is not None:
        kw['textvariable'] = textvariable
    return tk.Entry(parent, **kw)


def _section(parent, title):
    return tk.LabelFrame(
        parent, text=title, bg=BG, fg=BTN_BG,
        font=FONT_BOLD, bd=1, relief='groove', padx=6, pady=4,
    )


# ---------------------------------------------------------------------------
# Binary detection
# ---------------------------------------------------------------------------
def find_catdcd():
    name = 'catdcd.exe' if _OS == 'Windows' else 'catdcd'
    found = shutil.which(name)
    if found:
        return found
    here = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    candidate = os.path.join(here, name)
    if os.path.isfile(candidate):
        return candidate
    for path in ['/usr/local/bin/catdcd', '/opt/catdcd/catdcd',
                 '/opt/homebrew/bin/catdcd']:
        if os.path.isfile(path):
            return path
    return None


def find_vmd():
    found = shutil.which('vmd')
    if found:
        return found
    for path in [
        '/home/ruben/vmd-2.0.0a9/bin/vmd',
        '/usr/local/bin/vmd',
        '/opt/vmd/bin/vmd',
        '/Applications/VMD.app/Contents/MacOS/VMD',
        r'C:\Program Files\VMD\vmd.exe',
    ]:
        if os.path.isfile(path):
            return path
    return None


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------
class CatDCDApp:

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title('CatDCD – Concatenate & Filter DCD Files')
        root.configure(bg=BG)
        root.resizable(True, True)

        self.catdcd_path = tk.StringVar()
        self.vmd_path    = tk.StringVar()
        self.psf_file    = tk.StringVar()
        self.output_dir  = tk.StringVar()
        self.output_name = tk.StringVar(value='output.dcd')
        self.remove_solv = tk.BooleanVar(value=False)
        self.atom_sel    = tk.StringVar()
        self.dcd_files: list[str] = []
        self.run_btn:  RoundedButton
        self.log:      tk.Text
        self.listbox:  tk.Listbox

        detected = find_catdcd()
        if detected:
            self.catdcd_path.set(detected)
        detected_vmd = find_vmd()
        if detected_vmd:
            self.vmd_path.set(detected_vmd)

        self._build_ui()

    # ------------------------------------------------------------------
    def _build_ui(self):
        p = PAD

        # ── Step 1: Concatenate ────────────────────────────────────────
        sec1 = _section(self.root, 'Step 1 – Concatenate DCD Files  (catdcd)')
        sec1.pack(fill='x', padx=p, pady=(p, 4))

        row1a = tk.Frame(sec1, bg=BG)
        row1a.pack(fill='x', pady=2)
        _lbl(row1a, 'catdcd:  ').pack(side='left')
        _entry(row1a, textvariable=self.catdcd_path).pack(
            side='left', fill='x', expand=True, padx=4)
        _btn(row1a, 'Browse…', self._browse_catdcd).pack(side='left')

        btn_row = tk.Frame(sec1, bg=BG)
        btn_row.pack(fill='x', pady=(6, 4))
        for txt, cmd in [
            ('Add files…',      self._add_files),
            ('Remove selected', self._remove_selected),
            ('Move up',         self._move_up),
            ('Move down',       self._move_down),
            ('Clear all',       self._clear_all),
        ]:
            _btn(btn_row, txt, cmd).pack(side='left', padx=(0, 4))

        lb_frame = tk.Frame(sec1, bg=BG)
        lb_frame.pack(fill='both', expand=True)
        sb = tk.Scrollbar(lb_frame)
        sb.pack(side='right', fill='y')
        self.listbox = tk.Listbox(
            lb_frame, yscrollcommand=sb.set, height=8,
            bg=BG_IN, fg=FG,
            selectbackground=BTN_BG, selectforeground=BTN_FG,
            font=FONT, relief='solid', bd=1,
        )
        self.listbox.pack(side='left', fill='both', expand=True)
        sb.config(command=self.listbox.yview)

        # ── Step 2: Filter atoms (optional) ───────────────────────────
        sec2 = _section(self.root, 'Step 2 – Filter Atoms  (VMD, optional)')
        sec2.pack(fill='x', padx=p, pady=4)

        row2a = tk.Frame(sec2, bg=BG)
        row2a.pack(fill='x', pady=2)
        _lbl(row2a, 'VMD:     ').pack(side='left')
        _entry(row2a, textvariable=self.vmd_path).pack(
            side='left', fill='x', expand=True, padx=4)
        _btn(row2a, 'Browse…', self._browse_vmd).pack(side='left')

        row2b = tk.Frame(sec2, bg=BG)
        row2b.pack(fill='x', pady=2)
        _lbl(row2b, 'PSF file:').pack(side='left')
        _entry(row2b, textvariable=self.psf_file).pack(
            side='left', fill='x', expand=True, padx=4)
        _btn(row2b, 'Browse…', self._browse_psf).pack(side='left', padx=(0, 4))
        _recent_btn(row2b, 'psf', self.psf_file).pack(side='left')

        tk.Checkbutton(
            sec2, text='Remove solvent / ions',
            variable=self.remove_solv,
            bg=BG, fg=FG, selectcolor=BG_IN, disabledforeground='#666666',
            activebackground=BG, activeforeground=FG, font=FONT,
        ).pack(anchor='w', pady=(4, 2))

        sel_row = tk.Frame(sec2, bg=BG)
        sel_row.pack(fill='x')
        _lbl(sel_row, 'Selection:').pack(side='left')
        _entry(sel_row, textvariable=self.atom_sel, width=38).pack(
            side='left', fill='x', expand=True, padx=4)

        tk.Label(
            sec2,
            text='Example: protein and resid 92 to 293'
                 '   (full VMD selection syntax; requires PSF)\n'
                 'A matching PSF for the filtered trajectory will be written automatically.',
            bg=BG, fg='#888888', font=FONT_HINT, anchor='w', justify='left',
        ).pack(fill='x', pady=(2, 0))

        # ── Output ─────────────────────────────────────────────────────
        sec3 = _section(self.root, 'Output')
        sec3.pack(fill='x', padx=p, pady=4)

        row3a = tk.Frame(sec3, bg=BG)
        row3a.pack(fill='x', pady=2)
        _lbl(row3a, 'Directory:').pack(side='left')
        _entry(row3a, textvariable=self.output_dir).pack(
            side='left', fill='x', expand=True, padx=4)
        _btn(row3a, 'Browse…', self._browse_output_dir).pack(side='left', padx=(0, 4))
        _recent_btn(row3a, 'out_dir', self.output_dir).pack(side='left')

        row3b = tk.Frame(sec3, bg=BG)
        row3b.pack(fill='x', pady=2)
        _lbl(row3b, 'Filename: ').pack(side='left')
        _entry(row3b, textvariable=self.output_name, width=38).pack(
            side='left', fill='x', expand=True, padx=4)

        # ── Run bar ────────────────────────────────────────────────────
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill='x', padx=p, pady=(4, 2))
        _lbl(bar, 'Output log:').pack(side='left')
        _btn(bar, 'Clear log', self._clear_log, width=110).pack(
            side='right', padx=(4, 0))
        self.run_btn = _btn(bar, 'Run', self._run, width=110)
        self.run_btn.pack(side='right')

        # ── Log ────────────────────────────────────────────────────────
        log_frame = tk.Frame(self.root, bg=BG)
        log_frame.pack(fill='both', expand=False, padx=p, pady=(0, p))
        log_sb = tk.Scrollbar(log_frame)
        log_sb.pack(side='right', fill='y')
        self.log = tk.Text(
            log_frame, height=8, state='disabled',
            yscrollcommand=log_sb.set,
            bg=LOG_BG, fg=LOG_FG, font=FONT_MONO,
            relief='solid', bd=1, insertbackground=LOG_FG,
        )
        self.log.pack(side='left', fill='both', expand=True)
        log_sb.config(command=self.log.yview)

        self.root.update_idletasks()
        self.root.minsize(700, 680)

    # ------------------------------------------------------------------
    # Browse helpers
    # ------------------------------------------------------------------
    def _browse_catdcd(self):
        ft = ([('Executable', '*.exe'), ('All files', '*.*')]
              if _OS == 'Windows' else [('All files', '*')])
        path = filedialog.askopenfilename(title='Select catdcd binary', filetypes=ft)
        if path:
            self.catdcd_path.set(path)

    def _browse_vmd(self):
        ft = ([('Executable', '*.exe'), ('All files', '*.*')]
              if _OS == 'Windows' else [('All files', '*')])
        path = filedialog.askopenfilename(title='Select VMD binary', filetypes=ft)
        if path:
            self.vmd_path.set(path)

    def _browse_psf(self):
        path = filedialog.askopenfilename(
            title='Select PSF file',
            filetypes=[('PSF files', '*.psf'), ('All files', '*.*')],
        )
        if path:
            self.psf_file.set(path)
            _recent.add('psf', path)

    def _add_files(self):
        paths = filedialog.askopenfilenames(
            title='Select DCD files',
            filetypes=[('DCD trajectory files', '*.dcd'), ('All files', '*.*')],
        )
        for path in paths:
            if path not in self.dcd_files:
                self.dcd_files.append(path)
                self.listbox.insert('end', path)

    def _remove_selected(self):
        for idx in reversed(self.listbox.curselection()):
            self.listbox.delete(idx)
            del self.dcd_files[idx]

    def _move_up(self):
        sel = list(self.listbox.curselection())
        if not sel or sel[0] == 0:
            return
        for idx in sel:
            self.dcd_files[idx - 1], self.dcd_files[idx] = (
                self.dcd_files[idx], self.dcd_files[idx - 1])
            text = self.listbox.get(idx)
            self.listbox.delete(idx)
            self.listbox.insert(idx - 1, text)
            self.listbox.selection_set(idx - 1)

    def _move_down(self):
        sel = list(self.listbox.curselection())
        if not sel or sel[-1] == self.listbox.size() - 1:
            return
        for idx in reversed(sel):
            self.dcd_files[idx + 1], self.dcd_files[idx] = (
                self.dcd_files[idx], self.dcd_files[idx + 1])
            text = self.listbox.get(idx)
            self.listbox.delete(idx)
            self.listbox.insert(idx + 1, text)
            self.listbox.selection_set(idx + 1)

    def _clear_all(self):
        self.listbox.delete(0, 'end')
        self.dcd_files.clear()

    def _browse_output_dir(self):
        path = filedialog.askdirectory(title='Select output directory')
        if path:
            self.output_dir.set(path)
            _recent.add('out_dir', path)

    # ------------------------------------------------------------------
    # Log helpers
    # ------------------------------------------------------------------
    def _log_msg(self, msg: str):
        self.log.config(state='normal')
        self.log.insert('end', msg)
        self.log.see('end')
        self.log.config(state='disabled')

    def _clear_log(self):
        self.log.config(state='normal')
        self.log.delete('1.0', 'end')
        self.log.config(state='disabled')

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------
    def _run(self):
        catdcd   = self.catdcd_path.get().strip()
        vmd      = self.vmd_path.get().strip()
        psf      = self.psf_file.get().strip()
        out_dir  = self.output_dir.get().strip()
        out_name = self.output_name.get().strip()
        sel      = self.atom_sel.get().strip()
        filtering = bool(psf and (self.remove_solv.get() or sel))

        if not catdcd:
            messagebox.showerror('Missing binary', 'Please specify the catdcd binary path.')
            return
        if not os.path.isfile(catdcd):
            messagebox.showerror('Binary not found', f'catdcd not found:\n{catdcd}')
            return
        if not self.dcd_files:
            messagebox.showerror('No input files', 'Please add at least one DCD file.')
            return
        if not out_dir:
            messagebox.showerror('No output directory', 'Please select an output directory.')
            return
        if not out_name:
            messagebox.showerror('No output name', 'Please enter an output filename.')
            return
        if filtering:
            if not vmd:
                messagebox.showerror('Missing VMD',
                    'VMD is required for atom filtering.\n'
                    'Please specify the VMD binary path.')
                return
            if not os.path.isfile(vmd):
                messagebox.showerror('VMD not found', f'VMD binary not found:\n{vmd}')
                return
        if not out_name.lower().endswith('.dcd'):
            out_name += '.dcd'

        os.makedirs(out_dir, exist_ok=True)
        output_path = os.path.join(out_dir, out_name)
        output_psf  = os.path.join(out_dir, os.path.splitext(out_name)[0] + '.psf')

        _recent.add('out_dir', out_dir)

        self._clear_log()
        self.run_btn.configure(state='disabled', bg=BTN_DIS)

        def _worker():
            tmp_dcd = None
            tmp_tcl = None
            try:
                # ── Step 1: catdcd concatenation ──────────────────────
                cat_out = tmp_dcd if filtering else output_path
                if filtering:
                    fd, tmp_dcd = tempfile.mkstemp(suffix='.dcd')
                    os.close(fd)
                    cat_out = tmp_dcd
                else:
                    cat_out = output_path

                cmd1 = [catdcd, '-o', cat_out] + self.dcd_files
                self.root.after(0, self._log_msg,
                    'Step 1 – Concatenating DCDs:\n  '
                    + ' '.join(f'"{c}"' if ' ' in c else c for c in cmd1)
                    + '\n\n')

                proc1 = subprocess.Popen(
                    cmd1, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                )
                for line in proc1.stdout or []:
                    self.root.after(0, self._log_msg, line)
                proc1.wait()

                if proc1.returncode != 0:
                    self.root.after(0, self._log_msg,
                        f'\ncatdcd exited with code {proc1.returncode}\n')
                    self.root.after(0, messagebox.showerror, 'catdcd failed',
                        f'catdcd exited with code {proc1.returncode}.\nSee log.')
                    return

                if not filtering:
                    self.root.after(0, self._log_msg, f'\nDone!  Output: {output_path}\n')
                    self.root.after(0, messagebox.showinfo, 'Success',
                        f'Concatenation complete.\nOutput: {output_path}')
                    return

                # ── Step 2: VMD atom filter + write matching PSF ──────
                if sel and self.remove_solv.get():
                    vmd_sel = f'({sel}) and not (water or ions)'
                elif sel:
                    vmd_sel = sel
                else:
                    vmd_sel = 'not (water or ions)'

                # Braces safely quote paths and strings in Tcl
                tcl = (
                    f'mol load psf {{{psf}}} dcd {{{tmp_dcd}}}\n'
                    f'set sel [atomselect top {{{vmd_sel}}}]\n'
                    f'$sel writepsf {{{output_psf}}}\n'
                    f'animate write dcd {{{output_path}}} '
                    f'sel $sel waitfor all top\n'
                    f'quit\n'
                )
                fd2, tmp_tcl = tempfile.mkstemp(suffix='.tcl')
                with os.fdopen(fd2, 'w') as f:
                    f.write(tcl)

                cmd2 = [vmd, '-dispdev', 'text', '-e', tmp_tcl]
                self.root.after(0, self._log_msg,
                    f'\nStep 2 – Filtering atoms  (selection: "{vmd_sel}"):\n  '
                    + ' '.join(f'"{c}"' if ' ' in c else c for c in cmd2)
                    + '\n\n')

                proc2 = subprocess.Popen(
                    cmd2, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                )
                for line in proc2.stdout or []:
                    self.root.after(0, self._log_msg, line)
                proc2.wait()

                if proc2.returncode != 0:
                    self.root.after(0, self._log_msg,
                        f'\nVMD exited with code {proc2.returncode}\n')
                    self.root.after(0, messagebox.showerror, 'VMD failed',
                        f'VMD exited with code {proc2.returncode}.\nSee log.')
                    return

                if not os.path.exists(output_path):
                    self.root.after(0, self._log_msg,
                        '\nWarning: VMD exited cleanly but output DCD was not created.\n'
                        'Check the log — the selection may have matched 0 atoms.\n')
                    self.root.after(0, messagebox.showwarning, 'No output file',
                        'VMD completed but the output DCD was not written.\n'
                        'Check that the selection matches atoms in the PSF.')
                    return

                psf_note = (f'\n  PSF: {output_psf}'
                            if os.path.exists(output_psf)
                            else '\n  (PSF write may have failed — check log)')
                self.root.after(0, self._log_msg,
                    f'\nDone!\n  DCD: {output_path}{psf_note}\n')
                self.root.after(0, messagebox.showinfo, 'Success',
                    f'Processing complete.\n\nDCD: {output_path}\nPSF: {output_psf}')

            except Exception as exc:
                self.root.after(0, self._log_msg, f'\nError: {exc}\n')
                self.root.after(0, messagebox.showerror, 'Error', str(exc))
            finally:
                for tmp in (tmp_dcd, tmp_tcl):
                    if tmp and os.path.exists(tmp):
                        try:
                            os.unlink(tmp)
                        except OSError:
                            pass
                self.root.after(0, self._enable_run)

        threading.Thread(target=_worker, daemon=True).start()

    def _enable_run(self):
        self.run_btn.configure(state='normal', bg=BTN_BG)


# ---------------------------------------------------------------------------
def main():
    root = tk.Tk()
    root.configure(bg=BG)
    CatDCDApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
