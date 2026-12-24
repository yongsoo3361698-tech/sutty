"""Temporary: record which tooltips Sutty opens on a disposable runner."""
import ctypes, json, os, subprocess, sys, time, traceback
from pathlib import Path
from PIL import ImageGrab
app, out = str(Path(sys.argv[1]).resolve()), Path(sys.argv[2]); out.mkdir(exist_ok=True)
u = ctypes.windll.user32; u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
import uiautomation as auto
auto.SetGlobalSearchTimeout(5)
LOG = open(out/"log.txt", "w", encoding="utf-8")
def log(*a): print(*a, flush=True); print(*a, file=LOG, flush=True)
cfg = Path(os.environ["LOCALAPPDATA"])/"sutty"/"settings.json"; cfg.parent.mkdir(exist_ok=True)
cfg.write_text(json.dumps(dict(Theme="Dark", Language="ko", MainWindowWidth=1100, MainWindowHeight=700, LoadLocalShellProfile=False, RestoreWorkspaceOnStartup=False)), encoding="utf-8")
proc = subprocess.Popen([app])
def window(t=60):
    end = time.time()+t
    while time.time() < end:
        for c in auto.GetRootControl().GetChildren():
            if c.ProcessId == proc.pid and c.ClassName == "WinUIDesktopWin32WindowClass": return c
        time.sleep(.5)
    raise RuntimeError("no app window")
def walk(c, d=0):
    yield c, d
    if d < 40:
        try: kids = c.GetChildren()
        except Exception: kids = []
        for k in kids: yield from walk(k, d+1)
def visible(win, *names, type=None):
    r = []
    for c, _ in walk(win):
        try:
            if c.Name in names and (not type or c.ControlTypeName == type) and not c.IsOffscreen: r.append(c)
        except Exception: pass
    return r
def find(win, *names, type=None, t=8):
    end = time.time()+t
    while time.time() < end:
        r = visible(win, *names, type=type)
        if r: return r[0]
        time.sleep(.3)
    raise RuntimeError(f"not found {names}")
def rect(c): r = c.BoundingRectangle; return r.left, r.top, r.right, r.bottom
def move(x, y): auto.SetCursorPos(x-3, y); time.sleep(.05); u.mouse_event(1, 3, 0, 0, 0)
def press(): u.mouse_event(2,0,0,0,0); time.sleep(.05); u.mouse_event(4,0,0,0,0)
def click(c): l,t,r,b = rect(c); move((l+r)//2, (t+b)//2); time.sleep(.2); press(); time.sleep(.8)
def key(*vks):
    if u.GetForegroundWindow() != H: log("SKIPPED INPUT: app not in front", vks); return False
    for v in vks: u.keybd_event(v,u.MapVirtualKeyW(v,0),0,0); time.sleep(.03)
    for v in reversed(vks): u.keybd_event(v,u.MapVirtualKeyW(v,0),2,0); time.sleep(.03)
    return True
ALT, CTRL, SHIFT, TAB = 0x12, 0x11, 0x10, 9
uia = auto.uiautomation._AutomationClient.instance().IUIAutomation
COND = uia.CreateAndCondition(uia.CreatePropertyCondition(30003, 50022), uia.CreatePropertyCondition(30002, proc.pid))
def tips():
    r = set()
    try:
        a = uia.GetRootElement().FindAll(4, COND)
        for i in range(a.Length):
            e = a.GetElement(i); b = e.CurrentBoundingRectangle; r.add((e.CurrentName, b.left, b.top, b.right, b.bottom))
    except Exception as x: log("uia", x)
    return r
def shot(name): l,t,r,b = rect(win); ImageGrab.grab((max(l,0), max(t,0), r, b)).save(out/f"{name}.png")
def watch(name, seconds=3.5):
    start, seen = time.time(), {}
    while time.time()-start < seconds:
        for x in tips():
            if x not in seen: seen[x] = round(time.time()-start, 2); shot(f"{name}-{len(seen)}")
        time.sleep(.05)
    log("TIPS", name, [(k[0], "box", k[1:], "after", v) for k, v in seen.items()] or "none")
    if not seen: shot(name)
def step(name, f):
    try: f()
    except Exception: log("FAILED", name, traceback.format_exc(limit=3)); shot("failed-"+name.replace(" ","-"))
def away(): auto.SetCursorPos(1, 1); time.sleep(.6)
def front(): u.keybd_event(0x87,0,0,0); u.keybd_event(0x87,0,2,0); u.SetForegroundWindow(H); time.sleep(.5); log("front", u.GetForegroundWindow() == H)
def focus():
    c = auto.GetFocusedControl(); return (c.ControlTypeName, c.Name[:40], c.ClassName) if c else None
def page():
    names = []
    for c, _ in walk(win):
        try:
            if not c.IsOffscreen and c.ControlTypeName in ("TextControl","TabItemControl","EditControl") and c.Name: names.append(c.Name[:24])
        except Exception: pass
    return bool(visible(win, "보조 패널 닫기")), names
try:
    win = window(); H = win.NativeWindowHandle; time.sleep(6); front()
    u.SetWindowPos(H, 0, 120, 60, 0, 0, 5); time.sleep(.5); log("window", rect(win))
    for i in range(2):
        def open_tab(): click(find(win, "Add New Tab")); click(find(win, "로컬 PowerShell", "Local PowerShell")); time.sleep(6)
        step("open tab", open_tab)
    with open(out/"tree.txt","w",encoding="utf-8") as f:
        for c, d in walk(win):
            try: print("  "*d, c.ControlTypeName, repr(c.Name[:60]), c.AutomationId, c.ClassName, rect(c), "off" if c.IsOffscreen else "", file=f)
            except Exception: pass
    L,T,R,B = rect(win); cx, cy = (L+R)//2, (T+B)//2
    for name, x, y in [("terminal",cx,cy),("terminal-low",cx+150,cy+150),("titlebar",R-300,T+18),("header",cx,T+55),("header-low",cx,T+75),("rail-empty",L+24,cy+90),("bottom",cx,B-14)]:
        def hover(): away(); move(x, y); watch("hover-"+name)
        step("hover "+name, hover)
    def home(): away(); c = visible(win, "Home", "홈", type="ListItemControl")[0]; l,t,r,b = rect(c); move((l+r)//2,(t+b)//2); watch("hover-home-button")
    step("home tooltip", home)
    def click_terminal(): move(cx, cy); time.sleep(.2); press(); time.sleep(.5); away(); log("focus", focus())
    step("terminal focus", click_terminal)
    step("close home", lambda: click(find(win, "보조 패널 닫기")))
    for n in (1,2,3,4,5,6,7):
        def toggle():
            click_terminal(); before = page(); key(ALT, 0x30+n); watch(f"alt{n}-open"); opened = page(); f1 = focus()
            key(ALT, 0x30+n); watch(f"alt{n}-close"); closed = page()
            log(f"KEY Alt+{n}", "side panel", before[0], opened[0], closed[0], "new text", [x for x in opened[1] if x not in before[1]][:5], "same after close", before[1] == closed[1], "focus", f1, focus())
        step(f"alt {n}", toggle)
    for n in (8,9):
        def go(): click_terminal(); key(ALT, 0x31); time.sleep(1.5); a = page(); key(ALT, 0x30+n); watch(f"alt{n}"); b = page(); log(f"KEY Alt+{n}", "from", a[0], "to", b[0], "new text", [x for x in b[1] if x not in a[1]][:5], "focus", focus())
        step(f"alt {n}", go)
    key(ALT, 0x38); time.sleep(1)
    def tabs(): click_terminal(); key(CTRL, 0x31); watch("ctrl1"); key(CTRL, 0x32); watch("ctrl2")
    step("tab switch", tabs)
    def refocus():
        click_terminal(); other = subprocess.Popen(["notepad.exe"]); time.sleep(3); log("other in front", u.GetForegroundWindow() != H); front(); log("focus", focus()); watch("window-refocus"); other.kill()
    step("refocus", refocus)
    def tabbing():
        front(); click(visible(win, "Home", "홈", type="ListItemControl")[0]); away()
        for i in range(14): key(TAB); watch(f"tab{i:02}", 1.8); log("  focus", focus())
    step("tab key", tabbing)
    def copy():
        front(); click_terminal(); b = visible(win, "현재 화면 텍스트 복사"); log("copy buttons", [rect(x) for x in b]); l,t,r,bt = rect(b[0]); move((l+r)//2,(t+bt)//2); time.sleep(.2); press(); watch("copy-feedback", 3)
        log("clipboard", repr(auto.GetClipboardText()[:80]))
    step("copy", copy)
    def menu():
        if not visible(win, "서버 주소", type="EditControl"): click(find(win, "홈", type="ListItemControl"))
        click(find(win, "서버 주소", type="EditControl")); key(0x41); key(0x42); l,t,r,b = rect(find(win, "서버 주소", type="EditControl")); move(l+20,(t+b)//2); u.mouse_event(8,0,0,0,0); u.mouse_event(16,0,0,0,0); time.sleep(1.5); shot("text-menu"); key(0x1B)
    step("text menu", menu)
    def outside():
        # The same shortcuts with focus on an app control instead of the terminal.
        for n in (2, 4, 7):
            front(); click(find(win, "호스트" if n != 2 else "전송", type="ListItemControl")); away(); a = page(); key(ALT, 0x30+n); time.sleep(1.5); b = page(); key(ALT, 0x30+n); time.sleep(1.5); c = page()
            log(f"KEY outside Alt+{n}", "side panel", a[0], b[0], c[0], "new text", [x for x in b[1] if x not in a[1]][:5])
    step("outside terminal", outside)
finally:
    ImageGrab.grab().save(out/"desktop.png"); proc.kill(); LOG.close()
