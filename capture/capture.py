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
    if p.get_extra_info("username") == "rgb":
        while not (root/"go").exists(): await asyncio.sleep(.1)
        t = time.time()
        for i in range(0, 100000, 500):
            p.stdout.write("".join(f"\x1b[{38 if j%2 else 48};2;{(v:=(j*2654435761>>8)&0xffffff)>>16};{v>>8&255};{v&255}mx" for j in range(i, i+500)) + "\x1b[0m"); await p.stdout.drain()
        p.stdout.write("\r\nstream-end"); await p.stdout.drain(); (root/f"end-{time.time_ns()}").write_text(str(time.time()-t))
    else: p.stdout.write(SGR)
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
    cfg.parent.mkdir(exist_ok=True); base = dict(Theme="Dark", Language="ko", MainWindowWidth=1360, MainWindowHeight=850, LoadLocalShellProfile=False, RestoreWorkspaceOnStartup=False)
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
        try: kids = c.GetChildren()
        except Exception: kids = []
        for k in kids: yield from walk(k, depth+1, limit)
def dump(win, name):
    with open(out/f"tree-{name}.txt","w",encoding="utf-8") as f:
        for c, d in walk(win):
            try: r = c.BoundingRectangle; c.Name
            except Exception: continue
            print("  "*d, c.ControlTypeName, repr(c.Name[:70]), c.AutomationId, c.ClassName, (r.left,r.top,r.right,r.bottom), "off" if c.IsOffscreen else "", file=f)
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
    r = c.BoundingRectangle; auto.SetCursorPos((r.left+r.right)//2+6, r.bottom+2); time.sleep(.15); u.mouse_event(1,2,-1,0,0); time.sleep(.1); auto.SetCursorPos(r.left+(dx or (r.right-r.left)//2)-1, (r.top+r.bottom)//2); time.sleep(.1); u.mouse_event(1,1,0,0,0); time.sleep(.5)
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


def lang(ko, en): return en if LANG == "en" else ko
LANG = "ko"
def tab(win, index): click([c for c,_ in walk(win) if c.ControlTypeName=="TabItemControl"][index]); time.sleep(.8)
def back(win):
    try: click(find(win, "셸로 돌아가기", "Back to shell", timeout=1))
    except Exception: pass
def close_side(win):
    # The rail's side panel is the last close button; an SFTP-only tab has its own above it.
    all = [c for c,_ in walk(win) if c.ControlTypeName == "ButtonControl" and c.Name in ("보조 패널 닫기","Close side panel") and not c.IsOffscreen]
    if any(k.AutomationId in ("ConnectButton","SearchBox","HostSearchBox") or k.Name in ("호스트","Hosts") and k.ControlTypeName == "TextControl" for k,_ in walk(win)) and all: click(all[0] if all[0].BoundingRectangle.left > all[-1].BoundingRectangle.left else all[-1])
def esc(): u.keybd_event(0x1B,0,0,0); u.keybd_event(0x1B,0,2,0); time.sleep(.6)
def choose(win, combo_id, item):
    c = find(win, id=combo_id); c.SetFocus(); time.sleep(.3)
    names = json.loads(Path("capture/themes.json").read_text(encoding="utf-8")); u.keybd_event(0x24,0,1,0); u.keybd_event(0x24,0,3,0); time.sleep(.4)
    for _ in range(names.index(item)): u.keybd_event(0x28,0,1,0); u.keybd_event(0x28,0,3,0); time.sleep(.06)
    time.sleep(1.2); got = json.loads(cfg.read_text(encoding="utf-8"))["Theme"]
    if got != item: raise RuntimeError(f"theme {got} instead of {item}")
def theme(win, name):
    rail(win, lang("설정","Settings")); time.sleep(.6)
    click(find(win, lang("모양","Appearance"), type="ListItemControl")); choose(win, "ThemeRadios", name)
    log("theme now", json.loads(cfg.read_text(encoding="utf-8"))["Theme"])
def scene_settings(win, tag): park(win); return {f"{tag}-settings": shot(win, f"{tag}-settings")}
def scene_files(win, tag):
    r = {}
    back(win); tab(win, 0); park(win)
    a = find(win, "app.log"); click(a); hover(find(win, "nginx.conf")); r[f"{tag}-files"] = shot(win, f"{tag}-files")
    def combo():
        c = find(win, id="RemoteSortBox"); c.GetExpandCollapsePattern().Expand(); time.sleep(.7); hover(find(win, "크기", "Size", type="ListItemControl")); r[f"{tag}-combo"] = shot(win, f"{tag}-combo"); c.GetExpandCollapsePattern().Collapse(); time.sleep(.5)
    step("combo", combo)
    def tree():
        e = find(win, "원격 폴더 트리", "Remote folder tree", type="ButtonControl"); click(e); time.sleep(3.5)
        nodes = [c for c,_ in walk(win) if c.ControlTypeName == "TreeItemControl" and not c.IsOffscreen]; log("tree nodes", [n.Name for n in nodes])
        if len(nodes) == 1:
            r0 = nodes[0].BoundingRectangle; dump(win, "tree-"+tag); auto.SetCursorPos(r0.left+20, (r0.top+r0.bottom)//2); u.mouse_event(2,0,0,0,0); u.mouse_event(4,0,0,0,0); time.sleep(1.5); u.mouse_event(2,0,0,0,0); u.mouse_event(4,0,0,0,0); time.sleep(3); nodes = [c for c,_ in walk(win) if c.ControlTypeName == "TreeItemControl" and not c.IsOffscreen]
        assert len(nodes) > 1, "tree did not expand"; click(nodes[1]); time.sleep(.5); hover(nodes[-1]); r[f"{tag}-tree"] = shot(win, f"{tag}-tree"); click(e); time.sleep(.6)
    try: step("tree", tree)
    finally:
        for c,_ in walk(win):
            if c.ControlTypeName == "ButtonControl" and c.Name in ("원격 폴더 트리","Remote folder tree"):
                try: c.GetExpandCollapsePattern().Collapse()
                except Exception: pass
        time.sleep(.6)
    def menu():
        click(find(win, "Add New Tab")); time.sleep(.5); hover(find(win, "로컬 PowerShell", "Local PowerShell")); r[f"{tag}-menu"] = shot(win, f"{tag}-menu"); esc()
    step("menu", menu)
    def dialog():
        c = [c for c,_ in walk(win) if c.ControlTypeName == "ButtonControl" and ("파일명 검색" in c.Name or "remote filenames" in c.Name.lower())]; log("search", [x.Name for x in c]); click(c[0]); time.sleep(1)
        if tag not in dumped: dumped.add(tag); dump(win, f"dialog-{tag}")
        e = [c for c,_ in walk(win) if c.ControlTypeName == "EditControl" and c.HasKeyboardFocus]; e[0].GetValuePattern().SetValue("conf"); time.sleep(.5); park(win); r[f"{tag}-dialog"] = shot(win, f"{tag}-dialog"); esc()
    step("dialog", dialog); return r
dumped = set()
def scene_term(win, tag): back(win); tab(win, 1); park(win); time.sleep(1); return {f"{tag}-term": shot(win, f"{tag}-term")}
def start(W=1360, H=850, dpi=96, **k):
    settings(**k); win = open_session("sftp"); front(win); place(win, W, H, dpi); open_session("term"); win = window(); front(win); time.sleep(4); close_side(win); return win
def mem():
    q = "$p=Get-CimInstance Win32_Process; $s=@($p|?{$_.Name -eq 'sutty.exe'}|%{$_.ProcessId}); $n=$s; while($n){$n=@($p|?{$n -contains $_.ParentProcessId -and $s -notcontains $_.ProcessId}|%{$_.ProcessId}); $s+=$n}; foreach($i in $s){$x=Get-Process -Id $i -EA 0; if($x){$x.ProcessName+','+$x.PrivateMemorySize64}}"
    t = {}
    for l in subprocess.run(["powershell","-NoProfile","-Command",q], capture_output=True, text=True).stdout.split():
        n, b = l.rsplit(",",1); t[n] = t.get(n,0)+int(b)/1048576
    return {k: round(v) for k, v in t.items()}

resolution()
try:
    if part == "themes":
        scale(100); order = ["Dark","Nord","GitHub Dark","Light","Solarized Light"]
        win = start(); live = {}
        for name in order:
            tag = "live-" + name.replace(" ","")
            step("theme "+name, theme, win, name)
            for f in (scene_settings, scene_files, scene_term): live.update(step(f"{tag} {f.__name__}", f, win, tag) or {})
        close()
        for name in order[1:]:
            tag = "fresh-" + name.replace(" ",""); win = start(Theme=name); rail(win, "설정"); time.sleep(.8)
            for f in (scene_settings, scene_files, scene_term):
                for k, im in (step(f"{tag} {f.__name__}", f, win, tag) or {}).items():
                    a = live.get(k.replace("fresh","live"))
                    if a is None or a.size != im.size: log("DIFF", k, "not comparable"); continue
                    d = ImageChops.difference(a.convert("RGB"), im.convert("RGB")).convert("L").point(lambda v: 255 if v > 6 else 0)
                    n = d.histogram()[255]; log("DIFF", k, "pixels", n, "box", d.getbbox())
                    if n: d.save(out/f"diff-{k}.png")
            close()
    elif part == "close":
        scale(100); win = start()
        for name in ["VS Code Tomorrow Night Blue","Kanagawa Dragon","VS Code Red","Rosé Pine"]:
            step("theme", theme, win, name); step("files", scene_files, win, "close-"+name.replace(" ",""))
        for name in ["Min Light","Solarized Dark"]:
            step("theme", theme, win, name); step("term", scene_term, win, name.replace(" ","")+"-corrected")
            for state in ("original","restored"):
                def toggle():
                    rail(win, "설정"); time.sleep(.5); click(find(win, "터미널", type="ListItemControl")); time.sleep(.8)
                    t = find(win, id="ContrastCorrectionToggle"); t.GetTogglePattern().Toggle(); time.sleep(.8); park(win); shot(win, f"{name.replace(' ','')}-setting-{state}")
                    log("saved correction", json.loads(cfg.read_text(encoding="utf-8")).get("TerminalContrastCorrection"))
                step("toggle", toggle); step("term", scene_term, win, name.replace(" ","")+"-"+state)
        rail(win, "설정"); click(find(win, "터미널", type="ListItemControl")); find(win, id="ContrastCorrectionToggle").GetTogglePattern().Toggle(); time.sleep(2); close()
        launch(); win = window(); time.sleep(4); front(win); rail(win, "설정"); time.sleep(.8); click(find(win, "터미널", type="ListItemControl")); time.sleep(.8)
        log("after restart toggle state (0 = off)", find(win, id="ContrastCorrectionToggle").GetTogglePattern().ToggleState)
    elif part == "tree":
        scale(100)
        sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        def move(x, y): u.mouse_event(0x8001, int(x*65535/(sw-1)), int(y*65535/(sh-1)), 0, 0); time.sleep(.05)
        def row(win, name): return [c for c,_ in walk(win) if c.ControlTypeName == "TreeItemControl" and c.Name == name][0].BoundingRectangle
        for name in ("Nord", "Light"):
            win = start(Theme=name); back(win); tab(win, 0); tag = "tree-"+name
            def go():
                find(win, "원격 폴더 트리", type="ButtonControl").GetExpandCollapsePattern().Expand(); time.sleep(3)
                find(win, "/", type="TreeItemControl").GetExpandCollapsePattern().Expand(); time.sleep(3)
                r = row(win, "logs"); move((r.left+r.right)//2, (r.top+r.bottom)//2); u.mouse_event(2,0,0,0,0); time.sleep(.05); u.mouse_event(4,0,0,0,0); time.sleep(2.5)
                front(win); r = row(win, "releases"); x, y = (r.left+r.right)//2, (r.top+r.bottom)//2
                for dy in range(-40, 1, 4): move(x+dy, y+dy)
                move(x+3, y+1); move(x, y); time.sleep(1)
                p = w.POINT(); u.GetCursorPos(ctypes.byref(p)); im = ImageGrab.grab()
                for n in ("/", "logs", "releases", "백업"):
                    q = row(win, n); log("ROW", name, n, "colour", im.getpixel((q.right-60, (q.top+q.bottom)//2)), "cursor inside", q.left <= p.x < q.right and q.top <= p.y < q.bottom)
                shot(win, tag+"-select-hover")
            step("tree", go); close()
    elif part == "memory":
        scale(100)
        for on in (True, False):
            for count in (1, 3):
                for f in root.glob("end-*"): f.unlink()
                (root/"go").unlink(missing_ok=True); settings(TerminalContrastCorrection=on, TerminalScrollbackLines=100, AutoCloseDisconnectedTabs=False)
                launch(); win = window(); time.sleep(5); m0 = mem()
                for i in range(count): launch(["-ssh","rgb@127.0.0.1","-P",str(port[0])]); time.sleep(3); win = window(); answer(win); time.sleep(3)
                m1 = mem(); (root/"go").touch(); end = time.time()+120
                while len(list(root.glob("end-*"))) < count and time.time() < end: time.sleep(.5)
                time.sleep(5); m2 = mem(); shot(win, f"memory-{'corrected' if on else 'original'}-{count}")
                secs = [round(float(f.read_text()),1) for f in root.glob("end-*")]
                for i in range(count+1):
                    def shut():
                        click(find(win, "Close Tab")); time.sleep(1)
                        for c,_ in walk(win):
                            if c.ControlTypeName == "ButtonControl" and c.AutomationId == "PrimaryButton" and not c.IsOffscreen: c.GetInvokePattern().Invoke(); break
                        time.sleep(1.5)
                    step("close tab", shut)
                time.sleep(8); m3 = mem(); log("MEMORY", "corrected" if on else "original", "sessions", count, "app only", m0, "connected", m1, "after 100k RGB", m2, "tabs closed", m3, "stream seconds", secs); shot(win, f"memory-closed-{on}-{count}"); close()
    else:
        pct = int(part[1:]); log("scale ok", scale(pct)); dpi = pct*96//100
        for LANG in ("ko","en"):
            win = start(dpi=dpi, Language=LANG); W = min(1360, 1904*96//dpi); H = min(850, 1040*96//dpi)
            for size, (a, b) in {"normal":(W,H), "small":(720,480)}.items():
                tag = f"{part}-{LANG}-{size}"; front(win); place(win, a, b, dpi); log(tag, "logical", a, b)
                def pages():
                    rail(win, lang("설정","Settings")); time.sleep(.8); scene_settings(win, tag)
                    try: click(find(win, lang("터미널","Terminal"), type="ListItemControl", timeout=2))
                    except Exception: click(find(win, id="TogglePaneButton")); click(find(win, lang("터미널","Terminal"), type="ListItemControl"))
                    time.sleep(.8); park(win); shot(win, f"{tag}-settings-terminal")
                    rail(win, lang("호스트","Hosts")); time.sleep(1); park(win); shot(win, f"{tag}-hosts")
                step(tag+" pages", pages)
                def session():
                    close_side(win); back(win); tab(win, 0); park(win); shot(win, f"{tag}-files"); scene_term(win, tag)
                step(tag+" session", session)
                dump(win, tag)
            close()
finally:
    ImageGrab.grab().save(out/"desktop.png"); close(); LOG.close()
