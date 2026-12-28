import AppKit

// The launcher's write end is the backend's parent lease. Normal Quit and
// abrupt launcher exit both close it, without enumerating any other processes.
final class Delegate: NSObject, NSApplicationDelegate {
    let child = Process()
    let pipe = Pipe()
    var waiting = false
    let testing = CommandLine.arguments.dropFirst().elementsEqual(["--test-session"])
    func failed() -> Never {
        if !testing {
            let alert = NSAlert()
            alert.messageText = "ESResearch could not start or stopped unexpectedly."
            alert.informativeText = "Keep the application intact. Check your default browser, free space and access to Application Support. If needed, extract a fresh Apple Silicon copy."
            alert.runModal()
        }
        exit(1)
    }

    func applicationDidFinishLaunching(_ n: Notification) {
        let root = Bundle.main.resourceURL!
        child.executableURL = root.appendingPathComponent("runtime/bin/python3.13")
        child.currentDirectoryURL = root
        child.arguments = ["-I", "-B", "start.py"] + (testing ? ["--test-session"] : [])
        child.standardInput = pipe
        child.standardOutput = testing ? FileHandle.standardOutput : FileHandle.nullDevice
        child.standardError = testing ? FileHandle.standardError : FileHandle.nullDevice
        child.terminationHandler = { process in
            DispatchQueue.main.async {
                if process.terminationStatus != 0 && !self.waiting { self.failed() }
                if self.waiting { NSApp.reply(toApplicationShouldTerminate: true) }
                else { NSApp.terminate(nil) }
            }
        }
        do { try child.run() } catch { failed() }
    }

    func applicationShouldTerminate(_ app: NSApplication) -> NSApplication.TerminateReply {
        if !child.isRunning { return .terminateNow }
        waiting = true
        pipe.fileHandleForWriting.closeFile()
        return .terminateLater
    }
}
let app = NSApplication.shared
let delegate = Delegate()
app.delegate = delegate
let menu = NSMenu()
let item = menu.addItem(withTitle: "ESResearch", action: nil, keyEquivalent: "")
item.submenu = NSMenu()
item.submenu!.addItem(withTitle: "Quit ESResearch", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
app.mainMenu = menu
app.run()
