import queue
import time
import traceback
import webbrowser


class UiBridge:

    BUDGET_S = 0.012  
    MAX_PER_TICK = 300

    def __init__(self):
        self._queue: queue.SimpleQueue = queue.SimpleQueue()
        self._root = None
        self._alive = False

    def post(self, fn, *args, **kwargs) -> None:
        self._queue.put((fn, args, kwargs))

    def attach(self, root) -> None:
        self._root = root
        self._alive = True
        self._tick()

    def detach(self) -> None:
        self._alive = False

    def _tick(self) -> None:
        if not self._alive:
            return
        deadline = time.monotonic() + self.BUDGET_S
        processed = 0
        while processed < self.MAX_PER_TICK and time.monotonic() < deadline:
            try:
                fn, args, kwargs = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn(*args, **kwargs)
            except Exception:  
                traceback.print_exc()
            processed += 1
        try:
            self._root.after(15 if not self._queue.empty() else 40, self._tick)
        except Exception:  
            self._alive = False


bridge = UiBridge()


def alive(widget) -> bool:
    try:
        return bool(widget.winfo_exists())
    except Exception:  
        return False


def make_modal(win, parent, width: int, height: int) -> None:
    try:
        parent.update_idletasks()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 3)
        win.geometry(f"{width}x{height}+{x}+{y}")
    except Exception:  # noqa: BLE001
        win.geometry(f"{width}x{height}")
    win.transient(parent)
    attempts = {"n": 0}

    def grab():
        if not alive(win):
            return
        try:
            win.lift()
            win.focus_force()
            win.grab_set()
        except Exception:  
            attempts["n"] += 1
            if attempts["n"] < 10:
                win.after(80, grab)

    win.after(120, grab)


def open_url(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass


def toplevel_of(widget):
    return widget.winfo_toplevel()


def fmt_date(iso: str) -> str:
    return (iso or "")[:10]
