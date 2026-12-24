"""Temporary: click left menu items again while their page is open on a disposable runner."""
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

import asyncio, secrets, threading, asyncssh
password = secrets.token_hex(16); port = [0]; ready = threading.Event()
files = Path(os.environ["RUNNER_TEMP"])/"remote"; files.mkdir(exist_ok=True); (files/"remote-sample.txt").write_text("sample")
local = Path(os.environ["RUNNER_TEMP"])/"local-shell-folder"; local.mkdir(exist_ok=True); (local/"local-sample.txt").write_text("sample")
class Server(asyncssh.SSHServer):
    def password_auth_supported(self): return True
    def validate_password(self, user, value): return value == password
async def shell(p):
    p.stdout.write("$ ")
    try: await p.stdin.read()
    except Exception: pass
def serve():
    async def main():
        s = await asyncssh.listen("127.0.0.1", 0, server_factory=Server, server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
            process_factory=shell, sftp_factory=lambda ch: asyncssh.SFTPServer(ch, chroot=str(files)))
        port[0] = s.sockets[0].getsockname()[1]; ready.set(); await asyncio.Event().wait()
    asyncio.run(main())
threading.Thread(target=serve, daemon=True).start(); ready.wait(20)
def state(name):
    close, path, names = False, None, set()
    for c, _ in walk(win):
        try:
            if c.IsOffscreen: continue
            n = c.Name
            if n in ("로컬 폴더 경로","원격 폴더 경로") and c.ControlTypeName == "EditControl": path = c.GetValuePattern().Value
            if n == "보조 패널 닫기": close = True
            if n in ("새 연결","로컬 폴더 경로","local-sample.txt","remote-sample.txt","셸로 돌아가기","원격 새로 고침","SSH 연결…","호스트 검색...","명령어 검색...","명령 일괄 실행","+ 새 대화"): names.add(n)
        except Exception: pass
    log("STATE", name, "| panel", close, "| path", path, "|", sorted(names), "| focus", focus()); shot(name)
def terminal():
    l,t,r,b = rect(win); move(l+300, t+150); time.sleep(.2); press(); time.sleep(.4)
def alt(n, wait=2): log("sent", n, key(ALT, 0x30+n)); time.sleep(wait)
def answer(seconds=40):
    end, done = time.time()+seconds, set()
    while time.time() < end and not {"pin","go"} <= done:
        for c, _ in walk(win):
            try:
                if c.IsOffscreen: continue
                if c.ControlTypeName == "EditControl" and c.GetPropertyValue(30019) and "pw" not in done: c.GetValuePattern().SetValue(password); done.add("pw"); time.sleep(.3)
                elif c.ControlTypeName == "ButtonControl" and c.IsEnabled and c.Name == "이번만 연결" and "pin" not in done: c.GetInvokePattern().Invoke(); done.add("pin"); time.sleep(.8); break
                elif c.ControlTypeName == "ButtonControl" and c.IsEnabled and c.Name == "연결" and "pw" in done and "go" not in done: c.GetInvokePattern().Invoke(); done.add("go"); time.sleep(.8); break
            except Exception: pass
        time.sleep(.3)
    log("ssh prompts", done)
def ink():
    # Bright pixels where the shell draws its first lines.
    l,t,r,b = rect(win); im = ImageGrab.grab((l+60, t+90, l+900, t+180)).convert("L"); return sum(im.histogram()[110:])
def prompt(more_than=60, seconds=30):
    end = time.time()+seconds
    while time.time() < end:
        n = ink()
        if n > more_than:
            time.sleep(1.5); n = ink(); log("shell text pixels", n); return n
        time.sleep(.3)
    raise RuntimeError("terminal never became ready")
def rail(name): click(find(win, name, type="ListItemControl")); time.sleep(1.2)
def again(tag, name):
    rail(name); state(f"{tag}-1-open"); rail(name); state(f"{tag}-2-again"); rail(name); state(f"{tag}-3-again")
def local_tab():
    click(find(win, "Add New Tab")); click(find(win, "로컬 PowerShell")); time.sleep(2); prompt()
    again("local-transfers", "전송"); terminal(); alt(3); state("local-transfers-4-alt3"); alt(3); state("local-transfers-5-alt3")
    # A live folder change must still reach the browser after the repeated clicks.
    rail("전송"); terminal(); [(key(v), time.sleep(.05)) for v in (0x43,0x44,0x20,0xBE,0xBE,0x0D)]; time.sleep(2); state("local-transfers-6-after-cd")
    for tag, name in (("home","홈"),("hosts","호스트"),("commands","명령"),("ai","AI 채팅"),("multi","다중 명령"),("settings","설정")):
        step(tag, lambda: again(tag, name))
    rail("전송"); state("transfers-after-others")
def ssh_tab():
    subprocess.Popen([app, "-ssh", "term@127.0.0.1", "-P", str(port[0])]); time.sleep(3); front(); answer(); time.sleep(3); front()
    try: click(find(win, "보조 패널 닫기", t=1))
    except Exception: pass
    again("ssh-transfers", "전송")
try:
    win = window(); H = win.NativeWindowHandle; time.sleep(5); front(); u.SetWindowPos(H, 0, 0, 0, 1000, 720, 4); time.sleep(.5)
    step("local", local_tab); step("ssh", ssh_tab)
finally:
    ImageGrab.grab().save(out/"desktop.png"); subprocess.run(["taskkill","/F","/T","/PID",str(proc.pid)], capture_output=True); LOG.close()
