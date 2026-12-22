"""Temporary: launch Sutty on a disposable runner and photograph it at several scales and themes."""
import asyncio, ctypes, json, os, secrets, subprocess, sys, threading, time, traceback
from ctypes import wintypes as w
from pathlib import Path
import asyncssh
from PIL import ImageGrab, ImageChops

part, app, out = sys.argv[1], str(Path(sys.argv[2]).resolve()), Path(sys.argv[3]); out.mkdir(exist_ok=True)
u = ctypes.windll.user32
u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
import uiautomation as auto
auto.SetGlobalSearchTimeout(5)
LOG = open(out / "log.txt", "w", encoding="utf-8")
def log(*a): print(*a, flush=True); print(*a, file=LOG, flush=True)

# ── display ──
class DEVMODE(ctypes.Structure):
    _fields_ = [("n", w.WCHAR*32), ("sv", w.WORD), ("dv", w.WORD), ("size", w.WORD), ("ex", w.WORD), ("fields", w.DWORD),
        ("pos", w.LONG*2), ("ori", w.DWORD), ("fix", w.DWORD), ("c", w.SHORT), ("dup", w.SHORT), ("y", w.SHORT), ("tt", w.SHORT), ("col", w.SHORT),
        ("form", w.WCHAR*32), ("lp", w.WORD), ("bpp", w.DWORD), ("W", w.DWORD), ("H", w.DWORD), ("fl", w.DWORD), ("hz", w.DWORD), ("rest", w.DWORD*8)]
def resolution():
    modes, i = set(), 0
    d = DEVMODE(); d.size = ctypes.sizeof(d)
    while u.EnumDisplaySettingsW(None, i, ctypes.byref(d)): modes.add((d.W, d.H)); i += 1
    log("modes", sorted(modes))
    for want in ((2560,1600),(2560,1440),(1920,1200),(1920,1080)):
        if want in modes:
            d.W, d.H = want; d.fields = 0x180000
            log("resolution", want, u.ChangeDisplaySettingsW(ctypes.byref(d), 0)); time.sleep(2); return
class HDR(ctypes.Structure): _fields_ = [("type", ctypes.c_int), ("size", w.UINT), ("lo", w.DWORD), ("hi", w.LONG), ("id", w.UINT)]
class GET(ctypes.Structure): _fields_ = [("h", HDR), ("min", ctypes.c_int), ("cur", ctypes.c_int), ("max", ctypes.c_int)]
class SET(ctypes.Structure): _fields_ = [("h", HDR), ("rel", ctypes.c_int)]
SCALES = [100,125,150,175,200,225,250,300,350,400,450,500]
def scale(percent):
    np, nm = w.UINT(), w.UINT(); u.GetDisplayConfigBufferSizes(2, ctypes.byref(np), ctypes.byref(nm))
    paths, modes = (ctypes.c_byte*(72*np.value))(), (ctypes.c_byte*(64*nm.value))()
    log("query", u.QueryDisplayConfig(2, ctypes.byref(np), paths, ctypes.byref(nm), modes, None))
    src = ctypes.cast(paths, ctypes.POINTER(w.DWORD))
    def hdr(t, c): return HDR(t, ctypes.sizeof(c), src[0], ctypes.c_long(src[1]).value, src[2])
    g = GET(); g.h = hdr(-3, GET); log("get", u.DisplayConfigGetDeviceInfo(ctypes.byref(g)), g.min, g.cur, g.max)
    rec = -g.min; s = SET(); s.h = hdr(-4, SET); s.rel = SCALES.index(percent) - rec
    log("set", u.DisplayConfigSetDeviceInfo(ctypes.byref(s)), s.rel); time.sleep(3)
    m = u.MonitorFromPoint(w.POINT(10, 10), 1); x, y = w.UINT(), w.UINT()
    ctypes.windll.shcore.GetDpiForMonitor(m, 0, ctypes.byref(x), ctypes.byref(y)); log("monitor dpi", x.value, "wanted", percent*96//100)
    return x.value == percent*96//100

# ── loopback SSH/SFTP fixture ──
root = Path(os.environ["RUNNER_TEMP"]) / "fixture"; files = root / "files"; files.mkdir(parents=True, exist_ok=True)
for name in ("app.log","config.json","deploy.sh","README.md","한글 파일 이름이 아주 긴 배포 기록 2026-12-22.txt","nginx.conf","service.yaml"): (files/name).write_text("sample\n"*40, encoding="utf-8")
for name in ("logs","releases","백업"): (files/name).mkdir(exist_ok=True)
password = secrets.token_hex(16); port = [0]; ready = threading.Event()
SGR = "\r\n".join(["$ ls --color", " ".join(f"\x1b[{c}m{n}\x1b[0m" for c, n in zip(range(30,38), "black red green yellow blue magenta cyan white".split())),
    " ".join(f"\x1b[{c}m{n}\x1b[0m" for c, n in zip(range(90,98), "black red green yellow blue magenta cyan white".split())),
    "\x1b[38;5;208m256 color\x1b[0m \x1b[38;2;12;200;156mRGB\x1b[0m [\x1b[8mconcealed\x1b[0m]", "$ "])
class Server(asyncssh.SSHServer):
    def password_auth_supported(self): return True
    def validate_password(self, user, value): return value == password
async def shell(p): 
    p.stdout.write(SGR); 
    try: await p.stdin.read()
    except Exception: pass
def serve():
    async def main():
        s = await asyncssh.listen("127.0.0.1", 0, server_factory=Server, server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
            process_factory=shell, sftp_factory=lambda ch: asyncssh.SFTPServer(ch, chroot=str(files)))
        port[0] = s.sockets[0].getsockname()[1]; ready.set(); await asyncio.Event().wait()
    asyncio.run(main())
threading.Thread(target=serve, daemon=True).start(); ready.wait(20)

# ── app driving ──
cfg = Path(os.environ["LOCALAPPDATA"]) / "sutty" / "settings.json"
def settings(**k):
    cfg.parent.mkdir(exist_ok=True); base = dict(Theme="Dark", Language="ko", MainWindowWidth=1360, MainWindowHeight=850, LoadLocalShellProfile=False)
    base.update(k); cfg.write_text(json.dumps(base), encoding="utf-8")
def pids():
    r = subprocess.run(["powershell","-NoProfile","-Command","(Get-Process sutty -EA 0).Id"], capture_output=True, text=True).stdout.split()
    return {int(x) for x in r}
def window(timeout=60):
    end = time.time()+timeout
    while time.time() < end:
        own = pids()
        for c in auto.GetRootControl().GetChildren():
            if c.ProcessId in own and c.ClassName == "WinUIDesktopWin32WindowClass": return c
        time.sleep(.5)
    raise RuntimeError("no app window")
def walk(c, depth=0, limit=40):
    yield c, depth
    if depth < limit:
        for k in c.GetChildren(): yield from walk(k, depth+1, limit)
def dump(win, name):
    with open(out/f"tree-{name}.txt","w",encoding="utf-8") as f:
        for c, d in walk(win):
            r = c.BoundingRectangle; print("  "*d, c.ControlTypeName, repr(c.Name[:70]), c.AutomationId, c.ClassName, (r.left,r.top,r.right,r.bottom), "off" if c.IsOffscreen else "", file=f)
def find(win, *names, type=None, id=None, timeout=8):
    end = time.time()+timeout
    while True:
        for c, _ in walk(win):
            try:
                if (id and c.AutomationId == id or names and c.Name in names) and (not type or c.ControlTypeName == type) and not c.IsOffscreen: return c
            except Exception: pass
        if time.time() > end: raise RuntimeError(f"not found {names or id}")
        time.sleep(.3)
def click(c):
    r = c.BoundingRectangle; auto.SetCursorPos((r.left+r.right)//2, (r.top+r.bottom)//2); time.sleep(.15); u.mouse_event(2,0,0,0,0); u.mouse_event(4,0,0,0,0); time.sleep(.6)
def hover(c, dx=None):
    r = c.BoundingRectangle; auto.SetCursorPos(r.left+(dx or (r.right-r.left)//2)-1, (r.top+r.bottom)//2); time.sleep(.1); u.mouse_event(1,1,0,0,0); time.sleep(.5)
def park(win): r = win.BoundingRectangle; auto.SetCursorPos(r.left+400, r.top+6); time.sleep(.4)
def front(win):
    h = win.NativeWindowHandle; u.keybd_event(0x12,0,0,0); u.SetForegroundWindow(h); u.keybd_event(0x12,0,2,0); time.sleep(.4); return u.GetForegroundWindow() == h
def place(win, W, H, dpi):
    # Client size is stored in pixels, so scale the logical size for the display.
    k = dpi/96; u.SetWindowPos(win.NativeWindowHandle, 0, 0, 0, int(W*k), int(H*k), 0x4); time.sleep(1.2)
def shot(win, name):
    r = win.BoundingRectangle; im = ImageGrab.grab((max(r.left,0), max(r.top,0), r.right, r.bottom)); im.save(out/f"{name}.png", optimize=True); log("shot", name, im.size); return im
def step(name, f, *a):
    try: return f(*a)
    except Exception: log("FAILED", name, traceback.format_exc(limit=3)); 
def launch(args=()):
    subprocess.Popen([app, *args]); 
def answer(win, seconds=40):
    """Trust the fixture host key and enter its random password."""
    end = time.time()+seconds; done = set()
    while time.time() < end:
        for c, _ in walk(win):
            try:
                if c.IsOffscreen: continue
                if c.ControlTypeName == "EditControl" and c.GetPropertyValue(30019) and "pw" not in done:
                    c.GetValuePattern().SetValue(password); done.add("pw"); time.sleep(.5)
                elif c.ControlTypeName == "ButtonControl" and c.IsEnabled and c.Name in ("이번만 연결","Connect once") and "pin" not in done:
                    c.GetInvokePattern().Invoke(); done.add("pin"); time.sleep(1); break
                elif c.ControlTypeName == "ButtonControl" and c.IsEnabled and c.Name in ("연결","Connect") and "pw" in done and "go" not in done:
                    c.GetInvokePattern().Invoke(); done.add("go"); time.sleep(1); break
            except Exception: pass
        if {"pin","go"} <= done: time.sleep(3); return True
        time.sleep(.4)
    log("answer incomplete", done); return False
def close():
    subprocess.run(["taskkill","/F","/IM","sutty.exe"], capture_output=True); time.sleep(1.5)
def open_session(kind):
    launch([f"sftp://files@127.0.0.1:{port[0]}/"] if kind == "sftp" else ["-ssh","term@127.0.0.1","-P",str(port[0])]); time.sleep(4); win = window(); answer(win); return win
def rail(win, *names): click(find(win, *names, type="ListItemControl"))

resolution()
try:
    pct = 100 if part == "themes" else int(part[1:]); ok = scale(pct); dpi = pct*96//100
    log("scale ok", ok)
    settings()
    win = open_session("sftp"); front(win); place(win, 1360, 850, dpi); dump(win, "sftp"); shot(win, "sftp")
    win = open_session("term"); front(win); dump(win, "term"); shot(win, "term")
    step("settings", rail, win, "설정"); time.sleep(1); dump(win, "settings"); shot(win, "settings")
    step("hosts", rail, win, "호스트"); time.sleep(1); dump(win, "hosts"); shot(win, "hosts")
finally:
    ImageGrab.grab().save(out/"desktop.png"); close(); LOG.close()
