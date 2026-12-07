import Foundation
import SwiftUI

/// Re-exec as root via `sudo -n` (this bench Mac already has passwordless sudo) if not
/// already root; falls back to a GUI admin-password prompt via osascript otherwise.
/// Only the T1 bring-up/ifconfig/tcpdump path actually needs root (UART and CAN both work
/// fully unprivileged, confirmed on this bench -- see hardware/bench/bench_setup.md), but
/// the whole app is elevated up front per the single-launch requirement.
func reexecAsRootIfNeeded() {
    guard getuid() != 0 else { return }
    guard let execPath = Bundle.main.executablePath else {
        FileHandle.standardError.write(Data("cannot resolve own executable path for elevation\n".utf8))
        exit(1)
    }

    func exec(_ path: String, _ args: [String]) -> Never {
        var cArgs: [UnsafeMutablePointer<CChar>?] = args.map { strdup($0) }
        cArgs.append(nil)
        execv(path, &cArgs)
        // only reached if execv itself failed to start the new image
        FileHandle.standardError.write(Data("execv \(path) failed: \(String(cString: strerror(errno)))\n".utf8))
        exit(1)
    }

    if access("/usr/bin/sudo", X_OK) == 0 {
        // -n: fail instead of prompting on a TTY if sudo isn't already passwordless here.
        let check = Process()
        check.executableURL = URL(fileURLWithPath: "/usr/bin/sudo")
        check.arguments = ["-n", "true"]
        check.standardOutput = FileHandle.nullDevice
        check.standardError = FileHandle.nullDevice
        try? check.run()
        check.waitUntilExit()
        if check.terminationStatus == 0 {
            exec("/usr/bin/sudo", ["/usr/bin/sudo", "-n", execPath])
        }
    }
    // Fallback: GUI admin-password prompt (Touch ID / password), once.
    let script = "do shell script \"\(execPath)\" with administrator privileges"
    exec("/usr/bin/osascript", ["/usr/bin/osascript", "-e", script])
}

@main
struct BenchMonitorApp: App {
    @StateObject private var appState = AppState()

    init() {
        reexecAsRootIfNeeded()
    }

    var body: some Scene {
        WindowGroup("Bench Monitor (UART / CAN / T1)") {
            ContentView()
                .environmentObject(appState)
        }
    }
}
