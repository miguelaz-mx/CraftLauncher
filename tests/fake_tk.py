import itertools
import json
import sys
import time
import types
from pathlib import Path

SIGS = json.loads((Path(__file__).parent / "ctk_signatures.json").read_text())
BASE_CONFIGURE = {"bg_color", "width", "height"}
SCHED: list = []
_ids = itertools.count(1)


class TclError(Exception):
    pass


def run_due(limit=200):
    now = time.monotonic()
    for item in sorted([s for s in SCHED if s[0] <= now], key=lambda s: s[0])[:limit]:
        if item in SCHED:
            SCHED.remove(item)
            item[2](*item[3])


class FakeWidget:
    _KIND = "generic"

    def __init__(self, master=None, *args, **kwargs):
        sig = SIGS.get(type(self).__name__)
        if sig:
            allowed = set(sig["init"]) | {"cursor"} | set(sig.get("tk_passthrough", []))
            bad = set(kwargs) - allowed
            if bad:
                raise TypeError(f"{type(self).__name__}() no admite {sorted(bad)} (firma real: {sorted(allowed)})")
        self.master, self._kids, self._alive, self._value, self._kw = master, [], True, None, dict(kwargs)
        if master is not None and hasattr(master, "_kids"):
            master._kids.append(self)
        self.children = {}


    def configure(self, **kwargs):
        sig = SIGS.get(type(self).__name__)
        if sig and sig.get("configure") is not None:
            bad = set(kwargs) - set(sig["configure"]) - BASE_CONFIGURE - set(sig.get("tk_passthrough", []))
            if bad:
                raise ValueError(f"{type(self).__name__}.configure() no admite {sorted(bad)}")
        self._kw.update(kwargs)

    config = configure

    def cget(self, key):
        return self._kw.get(key)


    def get(self, *a):
        if self._value is not None:
            return self._value
        values = self._kw.get("values")
        if isinstance(self, (OptionMenuLike,)):
            return values[0] if values else ""
        return 0 if isinstance(self, SwitchLike) else ""

    def set(self, v):
        self._value = v

    def select(self):
        self._value = 1

    def deselect(self):
        self._value = 0

    def index(self, *a):
        return "1.0"


    def destroy(self):
        self._alive = False
        for k in list(self._kids):
            k.destroy()
        if self.master is not None and hasattr(self.master, "_kids") and self in self.master._kids:
            self.master._kids.remove(self)

    def winfo_exists(self):
        return 1 if self._alive else 0

    def winfo_children(self):
        return [k for k in self._kids if k._alive]

    def winfo_width(self):
        return 900

    def winfo_height(self):
        return 40

    def winfo_rootx(self):
        return 10

    def winfo_rooty(self):
        return 10

    def winfo_toplevel(self):
        w = self
        while getattr(w, "master", None) is not None:
            w = w.master
        return w

    def winfo_screenwidth(self):
        return 1920

    def winfo_screenheight(self):
        return 1080

    def after(self, ms, fn=None, *args):
        item = (time.monotonic() + ms / 1000, next(_ids), fn or (lambda: None), args)
        SCHED.append(item)
        return item[1]

    def after_cancel(self, ident):
        SCHED[:] = [s for s in SCHED if s[1] != ident]

    def __getattr__(self, name):  
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class OptionMenuLike(FakeWidget):
    pass


class SwitchLike(FakeWidget):
    pass


class FakeVar:
    def __init__(self, master=None, value=None, **k):
        self._v = value

    def get(self):
        return self._v

    def set(self, v):
        self._v = v


def _make_ctk():
    mod = types.ModuleType("customtkinter")
    for name in SIGS:
        base = OptionMenuLike if name in ("CTkOptionMenu", "CTkSegmentedButton", "CTkComboBox") else (
            SwitchLike if name in ("CTkSwitch", "CTkCheckBox") else FakeWidget)
        setattr(mod, name, type(name, (base,), {}))
    mod.CTk = type("CTk", (FakeWidget,), {"mainloop": lambda s: None})
    for var in ("StringVar", "IntVar", "BooleanVar", "DoubleVar"):
        setattr(mod, var, type(var, (FakeVar,), {}))
    mod.set_appearance_mode = mod.set_default_color_theme = lambda *a, **k: None
    
    mod.CTkToplevel = type("CTkToplevel", (FakeWidget,), {})
    return mod


class FakeTree(FakeWidget):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.items, self._sel = {}, []

    def insert(self, parent, index, iid=None, **kw):
        self.items[iid] = kw
        return iid

    def delete(self, *ids):
        for i in ids:
            self.items.pop(i, None)

    def get_children(self, *a):
        return list(self.items)

    def exists(self, iid):
        return iid in self.items

    def selection(self):
        return tuple(self._sel)

    def selection_set(self, iid):
        self._sel = [iid]


def install():
    ctk = _make_ctk()
    tk = types.ModuleType("tkinter")
    tk.TclError = TclError
    tk.Menu = type("Menu", (FakeWidget,), {})
    ttk = types.ModuleType("tkinter.ttk")
    ttk.Treeview = FakeTree
    ttk.Style = type("Style", (FakeWidget,), {})
    fd = types.ModuleType("tkinter.filedialog")
    fd.askopenfilename = fd.askdirectory = lambda **k: ""
    mb = types.ModuleType("tkinter.messagebox")
    mb.showerror = mb.showinfo = lambda *a, **k: None
    mb.askyesno = lambda *a, **k: True
    tk.ttk, tk.filedialog, tk.messagebox = ttk, fd, mb
    sys.modules.update({"customtkinter": ctk, "tkinter": tk, "tkinter.ttk": ttk,
                        "tkinter.filedialog": fd, "tkinter.messagebox": mb})
    return ctk
