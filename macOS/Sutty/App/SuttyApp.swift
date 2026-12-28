import SwiftUI

struct SuttyApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    private let size = SettingsStore.shared.current

    var body: some Scene {
        // One window, as on Windows. Closing it ends the app and its sessions.
        Window("Sutty", id: "main") {
            MainView(model: .shared).frame(minWidth: 720, minHeight: 480)
        }
        .windowStyle(.hiddenTitleBar)
        .defaultSize(width: CGFloat(size.mainWindowWidth), height: CGFloat(size.mainWindowHeight))
        .commands { AppCommands(model: .shared) }
    }
}

/// App shortcuts use Command only. Control belongs to the terminal.
private struct AppCommands: Commands {
    @ObservedObject var model: AppModel
    @ObservedObject var workspace: Workspace
    @ObservedObject private var store = SettingsStore.shared
    @ObservedObject private var dialogs = DialogCenter.shared

    init(model: AppModel) { (self.model, workspace) = (model, model.workspace) }

    private var isBlocked: Bool { dialogs.current != nil }
    private var canArrange: Bool { !isBlocked && !model.hidesTabs }

    var body: some Commands {
        CommandGroup(replacing: .appInfo) { Button(T("Sutty 정보", "About Sutty")) { model.openSettings(.about) }.disabled(isBlocked) }
        CommandGroup(replacing: .appSettings) {
            Button(T("설정…", "Settings…")) { model.open(.settings) }.keyboardShortcut(",").disabled(isBlocked)
        }
        CommandGroup(replacing: .newItem) {
            Button(T("새 탭…", "New Tab…")) {
                if model.hidesTabs { model.closePage() }
                model.showsNewTabMenu = true
            }
            .keyboardShortcut("t").disabled(isBlocked)
            Button(T("새 SSH 연결", "New SSH Connection")) {
                model.open(.home)
                model.home.moveFocus(to: .host)
            }
            .keyboardShortcut("n").disabled(isBlocked)
            Button(T("새 로컬 셸", "New Local Shell")) { Task { await model.openLocal() } }.disabled(isBlocked || !workspace.canOpen)
            Divider()
            Button(T("재연결", "Reconnect")) { if let session = workspace.activeSession { Task { await model.reconnect(session) } } }
                .keyboardShortcut("r").disabled(isBlocked || workspace.activeSession.map(model.canReconnect) != true)
        }
        CommandGroup(replacing: .saveItem) {
            Button(T("탭 닫기", "Close Tab")) { Task { await model.closeActive() } }.keyboardShortcut("w")
                .disabled(isBlocked || (workspace.sessions.isEmpty && workspace.layout.panes.count == 1 && !model.hidesTabs))
        }
        CommandGroup(after: .pasteboard) {
            Divider()
            Button(T("터미널 출력 검색…", "Find in Terminal…")) { TerminalFind.show() }.keyboardShortcut("f").disabled(isBlocked)
        }
        CommandMenu(T("화면", "Panes")) {
            Button(T("오른쪽으로 분할", "Split Right")) { model.split(.right) }
                .keyboardShortcut(PaneShortcut(store.current.splitPaneShortcut)?.keyboardShortcut).disabled(!canArrange)
            Button(T("아래로 분할", "Split Down")) { model.split(.down) }
                .keyboardShortcut(PaneShortcut(store.current.splitPaneDownShortcut)?.keyboardShortcut).disabled(!canArrange)
            Button(T("마지막 분할 합치기", "Merge Last Split")) { model.mergePanes() }
                .keyboardShortcut(PaneShortcut(store.current.mergePaneShortcut)?.keyboardShortcut).disabled(!canArrange || workspace.layout.panes.count == 1)
            Divider()
            focus(T("왼쪽 영역", "Pane to the Left"), .left, .leftArrow)
            focus(T("오른쪽 영역", "Pane to the Right"), .right, .rightArrow)
            focus(T("위 영역", "Pane Above"), .up, .upArrow)
            focus(T("아래 영역", "Pane Below"), .down, .downArrow)
            Divider()
            ForEach(1..<10) { number in
                Button(number == 9 ? T("마지막 탭", "Last Tab") : T("탭 \(number)", "Tab \(number)")) { workspace.select(number: number) }
                    .keyboardShortcut(KeyEquivalent(Character("\(number)")))
                    .disabled(isBlocked || workspace.sessions.count < (number == 9 ? 1 : number))
            }
        }
        CommandMenu(T("이동", "Go")) {
            ForEach(AppModel.Page.allCases, id: \.self) { page in
                Button(page.title) { model.navigate(page.rawValue) }
                    .keyboardShortcut(KeyEquivalent(Character("\(page.rawValue)")), modifiers: [.command, .option]).disabled(isBlocked)
            }
            Divider()
            Button(T("터미널", "Terminal")) { model.navigate(8) }.keyboardShortcut("8", modifiers: [.command, .option]).disabled(isBlocked)
            Button(T("세션 파일", "Session Files")) { model.navigate(9) }.keyboardShortcut("9", modifiers: [.command, .option]).disabled(isBlocked)
            Button(T("포트 포워딩", "Port Forwarding")) { model.show(.tunnels) }.disabled(isBlocked || workspace.activeSession?.ssh?.request.mode != .integrated)
        }
        CommandGroup(replacing: .help) {}
    }

    private func focus(_ title: String, _ direction: FocusDirection, _ key: KeyEquivalent) -> some View {
        Button(title) { workspace.focus(direction) }.keyboardShortcut(key, modifiers: [.command, .option])
            .disabled(!canArrange || workspace.layout.panes.count == 1)
    }
}

enum AppShortcuts {
    /// A held key runs its command once: it must not paste, open or close again and again.
    /// Only moving, deleting and undoing go on.
    static func actsAgain(_ event: NSEvent) -> Bool {
        guard event.isARepeat, event.modifierFlags.contains(.command) else { return true }
        return event.modifierFlags.contains(.function) || event.keyCode == 51 || event.charactersIgnoringModifiers?.lowercased() == "z"
    }
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationWillFinishLaunching(_ notification: Notification) {
        NSWindow.allowsAutomaticWindowTabbing = false
        // Without a bundle, as in tests, the app would have no menu and no window in front.
        NSApp.setActivationPolicy(.regular)
        FocusProbe.shared.begin()
        NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            FocusLog.write("key \(event.charactersIgnoringModifiers ?? "")|\(event.modifierFlags.rawValue >> 16) window=\(FocusLog.name(event.window)) first=\(FocusLog.name(event.window?.firstResponder)) keyWindow=\(FocusLog.name(NSApp.keyWindow))")
            guard AppShortcuts.actsAgain(event) else { return nil }
            guard let terminal = event.window?.firstResponder as? TerminalSurface else { return event }
            return terminal.prepare(event)
        }
    }

    /// ssh, sftp and telnet addresses that the user opened in another app.
    func application(_ application: NSApplication, open urls: [URL]) {
        if Launch.mode == .standard, !AppModel.shared.hasStarted { Launch.mode = .address }
        for url in urls { Task { await AppModel.shared.open(address: url.absoluteString) } }
    }

    func applicationWillTerminate(_ notification: Notification) {
        Launch.host?.stop()
        if LaunchRun.processExit != .success { exit(LaunchRun.processExit.rawValue) }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    // Quit only after every shell has been told to end, and forced to if it does not.
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        Task { sender.reply(toApplicationShouldTerminate: await AppModel.shared.quit()) }
        return .terminateLater
    }
}

/// Temporary: where the keyboard is after the app starts and after a tab opens, without UI automation.
@MainActor
final class FocusProbe {
    static let shared = FocusProbe()
    private var last = ""
    private var timer: Timer?

    private var model: AppModel { .shared }
    private var isAtTerminal: Bool {
        guard let view = model.workspace.activeSession?.view, let window = view.window else { return false }
        return window.firstResponder === view
    }
    private func state() -> String {
        let view = model.workspace.activeSession?.view
        return "tabs=\(model.workspace.sessions.count) placed=\(view?.window != nil) terminal=\(isAtTerminal) key=\(FocusLog.name(NSApp.keyWindow)) keyIsMain=\(view?.window != nil && NSApp.keyWindow === view?.window) active=\(NSApp.isActive) first=\(FocusLog.name(view?.window?.firstResponder))"
    }
    private func watch() {
        let now = state()
        if now != last { last = now; FocusLog.write("STATE " + now) }
    }
    private func pause(_ seconds: Double) async { try? await Task.sleep(for: .milliseconds(Int(seconds * 1000))) }

    func begin() {
        guard let mode = ProcessInfo.processInfo.environment["SUTTY_FOCUS_PROBE"] else { return }
        FocusLog.write("begin \(mode)")
        let timer = Timer(timeInterval: 0.02, repeats: true) { _ in MainActor.assumeIsolated { FocusProbe.shared.watch() } }
        RunLoop.main.add(timer, forMode: .common)
        self.timer = timer
        Task {
            for _ in 0..<200 where model.workspace.sessions.isEmpty { await pause(0.1) }
            await pause(3)
            FocusLog.write("RESULT launch \(isAtTerminal ? "ok" : "LOST") \(state())")
            if mode == "tabs" {
                for round in 1...10 {
                    await popover()
                    await result("popover \(round)")
                    _ = await model.openLocal()
                    await result("direct \(round)")
                }
            }
            exit(0)
        }
    }
    private func popover() async {
        model.showsNewTabMenu = true
        await pause(1)
        FocusLog.write("menu open: \(state())")
        model.showsNewTabMenu = false
        Task { await model.openLocal() }
        await pause(0.05)
    }
    private func result(_ what: String) async {
        await pause(2)
        FocusLog.write("RESULT \(what) \(isAtTerminal ? "ok" : "LOST") \(state())")
        await model.closeActive()
        await pause(1)
        FocusLog.write("RESULT \(what) closed \(isAtTerminal ? "ok" : "LOST") \(state())")
    }
}
