"""Temporary: drive split panes in the real app on a disposable runner."""
import ctypes, json, os, subprocess, sys, time, traceback
from pathlib import Path
from PIL import ImageGrab
app, out = str(Path(sys.argv[1]).resolve()), Path(sys.argv[2]); out.mkdir(exist_ok=True)
u = ctypes.windll.user32; u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
import uiautomation as auto
auto.SetGlobalSearchTimeout(5)
LOG = open(out/"log.txt", "w", encoding="utf-8"); T0 = time.time(); bad = []
def log(*a): a = (f"{time.time()-T0:6.1f}",)+a; print(*a, flush=True); print(*a, file=LOG, flush=True)
R = Path("C:/r.txt"); R.write_text("")
cfg = Path(os.environ["LOCALAPPDATA"])/"sutty"/"settings.json"; cfg.parent.mkdir(exist_ok=True)
cfg.write_text(json.dumps(dict(Theme="Dark", Language="ko", MainWindowWidth=1500, MainWindowHeight=900, RightPanelOpen=False, LoadLocalShellProfile=False, RestoreWorkspaceOnStartup=False)), encoding="utf-8")
proc = subprocess.Popen([app])
CTRL, SHIFT, ALT, ENTER, ESC, BS, INS = 0x11, 0x10, 0x12, 13, 27, 0xDC, 0x2D
def window(t=60):
    end = time.time()+t
    while time.time() < end:
        for c in auto.GetRootControl().GetChildren():
            if c.ProcessId == proc.pid and c.ClassName == "WinUIDesktopWin32WindowClass": return c
        time.sleep(.5)
    raise RuntimeError("no app window")
def walk(c, d=0):
    yield c
    if d < 30 and c.ClassName not in ("Chrome_WidgetWin_1", "Microsoft.UI.Xaml.Controls.WebView2"):
        try: kids = c.GetChildren()
        except Exception: kids = []
        for k in kids: yield from walk(k, d+1)
def rect(c): r = c.BoundingRectangle; return r.left, r.top, r.right, r.bottom
def find(name, t=6, type=None):
    end = time.time()+t
    while time.time() < end:
        for c in walk(win):
            try:
                if c.Name == name and not c.IsOffscreen and (not type or c.ControlTypeName == type): return c
            except Exception: pass
        time.sleep(.2)
    raise RuntimeError(f"not found {name}")
def has(name):
    try: find(name, .3); return True
    except RuntimeError: return False
def strips():
    """Visible tabs, grouped by strip, ordered like the panes: left to right, then down."""
    tabs = [rect(c) for c in walk(win) if c.ControlTypeName == "TabItemControl" and not c.IsOffscreen]
    groups = {}
    hosts = [rect(c) for c in walk(win) if c.Name == "화면 분할 메뉴"]
    for h in hosts: groups[h] = []
    for t in sorted(tabs):
        own = min((h for h in hosts if abs((h[1]+h[3])-(t[1]+t[3])) < 24 and h[0] >= t[2]-2), key=lambda h: h[0]); groups[own].append(t)
    return [groups[h] for h in sorted(groups, key=lambda h: (h[0]//60*0 + h[1]//60, h[0]))], sorted(hosts, key=lambda h: (h[1]//60, h[0]))
def sizes(): return [len(g) for g in strips()[0]]
W, HH = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
def pos(x, y): u.mouse_event(0x8001, int((int(x)+.5)*65536/W), int((int(y)+.5)*65536/HH), 0, 0)
def at(x, y):
    try: c = auto.ControlFromPoint(int(x), int(y)); return c.ControlTypeName, c.Name[:30], c.ClassName, rect(c)
    except Exception as e: return repr(e)
def down(): u.mouse_event(2, 0, 0, 0, 0)
def up(): u.mouse_event(4, 0, 0, 0, 0)
def click(x, y): pos(x, y); time.sleep(.15); down(); time.sleep(.05); up(); time.sleep(.5)
def mid(r): return (r[0]+r[2])//2, (r[1]+r[3])//2
def keys(*vks, hold=0):
    if u.GetForegroundWindow() != H: raise RuntimeError("app is not in front; input skipped")
    for v in vks: u.keybd_event(v, u.MapVirtualKeyW(v, 0), 0, 0); time.sleep(.02)
    for _ in range(hold): time.sleep(.04); u.keybd_event(vks[-1], u.MapVirtualKeyW(vks[-1], 0), 0, 0)
    for v in reversed(vks): u.keybd_event(v, u.MapVirtualKeyW(v, 0), 2, 0); time.sleep(.02)
def text(s):
    for ch in s:
        k = u.VkKeyScanW(ord(ch)); keys(*([SHIFT] if k >> 8 & 1 else []), k & 255)
def run(s): text(s); keys(ENTER)
def last(t=6):
    n = seen[0]; end = time.time()+t
    while time.time() < end:
        try: L = R.read_text(errors="ignore").split()
        except OSError: L = []
        if len(L) > n: seen[0] = len(L); return L[-1]
        time.sleep(.1)
    return None
seen = [0]
def who(): run("ac C:\\r.txt $env:T"); return last()
def go(n): keys(CTRL, 0x30+n); time.sleep(.7)
def order():
    r = []
    for n in range(1, sum(sizes())+1): go(n); r.append(who() or "?")
    return "".join(r)
def shot(n): ImageGrab.grab().save(out/f"{n}.png")
def check(name, got, want):
    ok = got == want; log("PASS" if ok else "FAIL", name, "" if ok else f"got {got!r} want {want!r}")
    if not ok: bad.append(name); shot("fail-"+"".join(c if c.isalnum() else "-" for c in name)[:50])
def step(name, f):
    try: f()
    except Exception: bad.append(name); log("ERROR", name, traceback.format_exc(limit=4)); up(); shot("error-"+name)
drags = [0]
def diag(t): open("C:/diag.txt", "a").write(f"--- {t}\n")
def drag(a, b, cancel=False, wait=.4, during=None):
    diag(f"drag {drags[0]+1} cancel={cancel}")
    drags[0] += 1; log("drag", drags[0], a, "->", b, "from", at(*a), "to", at(*b))
    ax, ay = a; bx, by = b; pos(ax, ay); time.sleep(.3); down(); time.sleep(.15)
    for i in range(1, 9): pos(ax+i*4, ay+i//2); time.sleep(.03)
    time.sleep(.3)
    for i in range(1, 21): pos(ax+32+(bx-ax-32)*i/20, ay+4+(by-ay-4)*i/20); time.sleep(.025)
    time.sleep(wait); p = auto.GetCursorPos(); log("  held", bool(u.GetAsyncKeyState(1) & 0x8000), "cursor", p); shot(f"drag-{drags[0]}")
    if during: during()
    if cancel: diag("press escape"); u.keybd_event(ESC, 1, 0, 0); time.sleep(.06); u.keybd_event(ESC, 1, 2, 0); time.sleep(.3)
    up(); time.sleep(1.2)
def tab(s, i): r = strips()[0][s][i]; return r[0]+24, (r[1]+r[3])//2
def after(s): r = strips()[0][s][-1]; return r[2]-6, (r[1]+r[3])//2
def split(): keys(CTRL, BS); time.sleep(.9)
def merge(): keys(CTRL, SHIFT, BS); time.sleep(.9)
def body(s):
    g, h = strips(); L, T, RR, B = rect(win); return h[s][0]-14, h[s][3]+150
def reset():
    for _ in range(4): merge()
    check("back to one pane", len(sizes()), 1)
def newtab(name):
    n = sum(sizes()); keys(CTRL, 0x54); time.sleep(1); shot("menu-"+name)
    for _ in range(2): keys(0x28); time.sleep(.1)
    keys(ENTER); end = time.time()+15
    while sum(sizes()) == n and time.time() < end: time.sleep(.3)
    end = time.time()+20
    while time.time() < end:
        time.sleep(1.5); run(f"$env:T='{name}'"); time.sleep(.4)
        if who() == name: return
try:
    win = window(); H = win.NativeWindowHandle; time.sleep(8)
    u.keybd_event(0x87, 0, 0, 0); u.keybd_event(0x87, 0, 2, 0); u.SetForegroundWindow(H); u.SetWindowPos(H, 0, 0, 0, min(1912, u.GetSystemMetrics(0)), min(1000, u.GetSystemMetrics(1)-40), 4); time.sleep(1)
    log("window", rect(win), "front", u.GetForegroundWindow() == H)
    def tabs():
        x, y = body(0); end = time.time()+60
        while time.time() < end:
            click(x, y); run("$env:T='1'"); time.sleep(1)
            if who() == "1": break
        time.sleep(3); click(x, y); keys(CTRL, 0x43)
        for n in "234": newtab(n)
        check("four tabs, each its own shell", (sizes(), order()), ([4], "1234"))
        keys(CTRL, 0x39); time.sleep(.6); check("Ctrl+9 is the last tab", who(), "4")
    step("tabs", tabs); shot("1-tabs")
    def splitting():
        go(2); split(); check("Ctrl+\\ adds one empty pane", (sizes(), has("탭을 여기로 드래그하세요")), ([4, 0], True)); shot("2-split")
        check("typing stays in tab 2 after the split", who(), "2")
        merge(); check("Ctrl+Shift+\\ removes the empty pane", (sizes(), who()), ([4], "2"))
        merge(); check("joining one pane does nothing", (sizes(), who()), ([4], "2"))
        keys(CTRL, BS, hold=15); time.sleep(.9); check("a held Ctrl+\\ splits once", (sizes(), who()), ([4, 0], "2"))
    step("splitting", splitting)
    def dragging():
        drag(tab(0, 2), body(1)); check("drop on the empty pane", (sizes(), who()), ([3, 1], "3")); shot("3-dropped")
        drag(tab(0, 2), after(1)); check("drop after a tab of the other pane", (sizes(), who()), ([2, 2], "4")); shot("4-two-two")
        check("Ctrl+1..4 count from the left", order(), "1234")
        drag(tab(0, 0), after(1)); check("a dragged tab gets the number of its new place", (sizes(), order()), ([1, 3], "2341"))
        go(1); drag(tab(1, 0), after(0)); check("drag back to the left", (sizes(), order()), ([2, 2], "2341"))
        go(3); drag(tab(0, 0), after(1), cancel=True); check("Escape keeps place and focus", (sizes(), who()), ([2, 2], "4")); check("order after Escape", order(), "2341")
        go(3); x, y = body(0); drag(tab(0, 0), (x, y+200)); check("a drop on a terminal keeps place and focus", (sizes(), who()), ([2, 2], "4"))
        drag(tab(1, 0), after(1)); check("reorder inside a pane", (sizes(), order()), ([2, 2], "2314"))
    step("dragging", dragging)
    def clicking():
        go(1); click(*body(1)); check("typing right after a click goes to the clicked pane", who(), "4")
        click(*body(0)); check("and back", who(), "2")
        auto.SetClipboardText("ac C:\\r.txt \"p$env:T\""); click(*body(1)); keys(SHIFT, INS); time.sleep(.6); keys(ENTER); check("paste goes to the clicked pane", last(), "p4")
        click(*body(0)); x, y = body(1); pos(x, y); time.sleep(.2); u.mouse_event(8, 0, 0, 0, 0); u.mouse_event(16, 0, 0, 0, 0); time.sleep(.8); keys(ENTER); check("right click pastes where it was clicked", last(), "p4")
        click(*tab(0, 0)); check("a click on a tab of the other pane", who(), "2")
    step("clicking", clicking)
    def shared():
        go(3); keys(ALT, 0x32); time.sleep(1.2); shot("5-hosts"); keys(ALT, 0x32); time.sleep(1); check("Alt+2 opens, closes, and returns to the pane", (sizes(), who()), ([2, 2], "1"))
        keys(ALT, 0x37); time.sleep(1.5); shot("6-settings"); click(*mid(rect(find("셸로 돌아가기")))); time.sleep(1); check("Settings and back", (sizes(), who()), ([2, 2], "1"))
        keys(ALT, 0x36); time.sleep(1.5); shot("7-multi"); keys(ALT, 0x36); time.sleep(1); check("Multi Command and back", (sizes(), who()), ([2, 2], "1"))
    step("shared", shared)
    def running():
        go(3); run("$w=$Host.UI.RawUI.WindowSize.Width;1..160|%{\"line $_\";sleep -m 100};ac C:\\r.txt \"done$env:T-$w-$($Host.UI.RawUI.WindowSize.Width)\"")
        time.sleep(1); drag(tab(1, 0), after(0)); drag(tab(0, 2), after(1)); merge(); r = last(25); shot("8-stream"); log("streamed", r)
        check("output keeps running through move and join", (r or "").startswith("done1-"), True); w = (r or "0-0-0").split("-"); check("the terminal grew with its pane", int(w[2]) > int(w[1]), True)
        check("one pane, all sessions", (sizes(), sorted(order())), ([4], list("1234")))
    step("running", running)
    def fullscreen():
        reset(); go(1); me = who(); run("& 'C:\\Program Files\\Git\\usr\\bin\\vim.exe' -u NONE C:\\v.txt"); time.sleep(2.5); text("ihello")
        split(); shot("9-vim-split"); check("Ctrl+\\ works inside Vim", sizes(), [4, 0]); drag(tab(0, 0), body(1)); text(" moved"); merge(); check("Ctrl+Shift+\\ works inside Vim", sizes(), [4]); shot("10-vim-joined")
        text(" joined"); keys(ESC); time.sleep(.3); text(":wq"); keys(ENTER); time.sleep(1.2)
        check("Vim got the text and no key of the shortcuts", Path("C:/v.txt").read_text().strip(), "hello moved joined"); check("the same shell is behind Vim", who(), me)
    step("fullscreen", fullscreen)
    def keeps():
        # Which key is lost, how often, and does it depend on Vim or on the wait after the drop?
        for vim in (True, False):
            for wait in (0, 0, 0, 1, 1, 1):
                reset(); go(1); name = f"vim={vim} extra wait={wait}"
                if vim: run("& 'C:\\Program Files\\Git\\usr\\bin\\vim.exe' -u NONE C:\\k.txt"); time.sleep(2); text("ggdGi")
                split(); drag(tab(0, 0), body(1)); time.sleep(wait); log("focus", (lambda c: c and (c.ControlTypeName, c.Name[:30], c.ClassName))(auto.GetFocusedControl()))
                if vim: text(" abc def"); keys(ESC); time.sleep(.3); text(":wq"); keys(ENTER); time.sleep(1); got = Path("C:/k.txt").read_text().rstrip("\n")
                else: text(" 'abc def' | sc C:\\k.txt"); keys(ENTER); time.sleep(1); got = " " + Path("C:/k.txt").read_text().strip()
                check(name, got, " abc def")
    step("keeps", keeps)
    def nested():
        reset(); split(); drag(tab(0, 0), body(1)); split(); check("split of the right pane", sizes(), [3, 1, 0]); drag(tab(0, 0), body(2)); shot("11-three")
        a = order(); click(*body(0)); w = who(); merge(); check("the newest pane joins first, focus stays", (sizes(), who()), ([2, 2], w)); check("order after the first join", order(), a)
        merge(); check("then the older one", (sizes(), order()), ([4], a))
    step("nested", nested)
    def downsplit():
        g, h = strips(); click(*mid(h[0])); time.sleep(.6); shot("12-menu"); click(*mid(rect(find("아래로 분할")))); time.sleep(1); shot("13-down"); check("split down from the menu", sizes(), [4, 0])
        L, T, RR, B = rect(win); drag(tab(0, 0), ((L+RR)//2, T+(B-T)*3//4)); check("drop on the lower pane", sizes(), [3, 1]); before = strips()[1][1][1]
        drag(((L+RR)//2, before-9), ((L+RR)//2, before-159)); shot("14-resized"); now = strips()[1][1][1]; log("lower strip", before, "->", now); check("the boundary follows the mouse", 120 < before-now < 180, True); reset()
    step("downsplit", downsplit)
    def lost():
        reset(); go(4); gone = who(); split(); drag(tab(0, 3), body(1)); check("one tab alone on the right", (sizes(), who()), ([3, 1], gone))
        run("sleep 5; exit"); drag(tab(1, 0), after(0), wait=.2, during=lambda: time.sleep(7)); shot("15-lost"); check("its pane folds when the session ends during the drag", sizes(), [3])
        a = order(); check("the other tabs can still be selected", len(set(a)), 3)
        split(); drag(tab(0, 0), body(1)); check("split and drag still work", (sizes(), who()), ([2, 1], a[0])); click(*body(0)); w = who(); check("panes can still be clicked", w in a[1:], True); merge(); check("join still works", (sizes(), who()), ([3], w))
        go(3); split(); drag(tab(0, 2), body(1)); run("exit"); time.sleep(2.5); check("a pane folds when its last session ends", sizes(), [2]); check("typing continues beside it", who() in a, True)
    step("lost", lost)
    log("alive", proc.poll() is None); shot("end")
finally:
    if os.path.exists("C:/diag.txt"): (out/"diag.txt").write_text(open("C:/diag.txt").read())
    ImageGrab.grab().save(out/"desktop.png"); proc.kill(); log("FAILED:", bad or "none"); LOG.close()
sys.exit(1 if bad else 0)
