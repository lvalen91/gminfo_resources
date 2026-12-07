import AppKit
import Foundation

@MainActor
final class AppState: ObservableObject {
    let uartState = ChannelState()
    let canState = ChannelState()
    let t1State = ChannelState()

    let uart: UARTChannel
    let can: CANChannel
    let t1: T1Channel

    let captureDirBox: CaptureDirectoryBox
    @Published var captureDirectory: URL {
        didSet { captureDirBox.url = captureDirectory }
    }

    init() {
        let defaultDir = realUserHomeDirectory().appendingPathComponent("Documents/BenchMonitorCaptures")
        captureDirectory = defaultDir
        captureDirBox = CaptureDirectoryBox(defaultDir)

        uart = UARTChannel(state: uartState, captureDir: captureDirBox)
        can = CANChannel(state: canState, captureDir: captureDirBox)
        t1 = T1Channel(state: t1State, captureDir: captureDirBox)
    }

    func chooseCaptureDirectory() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.allowsMultipleSelection = false
        panel.directoryURL = captureDirectory
        panel.prompt = "Choose"
        if panel.runModal() == .OK, let url = panel.url {
            captureDirectory = url
        }
    }

    func startAll() {
        try? FileManager.default.createDirectory(at: captureDirectory, withIntermediateDirectories: true)
        uart.start()
        can.start()
        t1.autoSelectInterface()
        t1.startPresenceWatch()
    }

    func decayAll() {
        uartState.decayIfQuiet()
        canState.decayIfQuiet()
        t1State.decayIfQuiet()
    }
}
