import Darwin
import Foundation

/// RX-only VIP console reader: 115200 8N1, no flow control (bench-validated settings,
/// see hardware/bench/bench_setup.md "UART baseline"). Never writes to the port.
/// Auto-discovers /dev/cu.usbserial-*|cu.SLAB_USBtoUART-*|cu.usbmodem* and reconnects
/// whenever the device path disappears and reappears (adapter unplug/replug).
final class UARTChannel {
    let state: ChannelState
    private var fd: Int32 = -1
    private var thread: Thread?
    private var running = false
    private let logger: LineLogger
    private let uiThrottle = UIUpdateThrottle()
    /// Local-time per-line stamp; only used from the UARTChannel I/O thread.
    private let timestampFormatter: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm:ss.SSS"
        return f
    }()

    init(state: ChannelState, captureDir: CaptureDirectoryBox) {
        self.state = state
        self.logger = LineLogger(prefix: "uart", directory: captureDir)
    }

    func start() {
        guard !running else { return }
        running = true
        let t = Thread { [weak self] in self?.loop() }
        t.name = "UARTChannel"
        thread = t
        t.start()
    }

    func stop() {
        running = false
        if fd >= 0 { close(fd); fd = -1 }
    }

    private func findDevicePath() -> String? {
        guard let entries = try? FileManager.default.contentsOfDirectory(atPath: "/dev") else { return nil }
        let prefixes = ["cu.usbserial", "cu.SLAB_USBtoUART", "cu.usbmodem"]
        let match = entries
            .filter { name in prefixes.contains { name.hasPrefix($0) } }
            .sorted()
            .first
        return match.map { "/dev/" + $0 }
    }

    private func openPort(_ path: String) -> Int32 {
        let f = open(path, O_RDONLY | O_NOCTTY | O_NONBLOCK)
        guard f >= 0 else { return -1 }
        var tio = termios()
        tcgetattr(f, &tio)
        cfmakeraw(&tio)
        cfsetispeed(&tio, speed_t(B115200))
        cfsetospeed(&tio, speed_t(B115200))
        tio.c_cflag |= tcflag_t(CS8 | CLOCAL | CREAD)
        tio.c_cflag &= ~tcflag_t(PARENB | CSTOPB)
        tio.c_iflag &= ~tcflag_t(IXON | IXOFF | IXANY)
        tcsetattr(f, TCSANOW, &tio)
        return f
    }

    private func loop() {
        var pending = Data()
        while running {
            if fd < 0 {
                guard let path = findDevicePath() else {
                    Thread.sleep(forTimeInterval: 1.0)
                    continue
                }
                Task { @MainActor in self.state.markConnecting() }
                let newFd = openPort(path)
                guard newFd >= 0 else {
                    Thread.sleep(forTimeInterval: 1.0)
                    continue
                }
                fd = newFd
                let name = path
                Task { @MainActor in
                    self.state.markConnectedIdle()
                    self.state.detail = name
                }
            }

            var buffer = [UInt8](repeating: 0, count: 4096)
            let n = read(fd, &buffer, buffer.count)
            if n > 0 {
                pending.append(contentsOf: buffer[0..<n])
                while let idx = pending.firstIndex(of: 0x0A) {
                    let lineData = pending[pending.startIndex..<idx]
                    pending.removeSubrange(pending.startIndex...idx)
                    let text = (String(data: lineData, encoding: .utf8)
                                ?? String(data: lineData, encoding: .isoLatin1) ?? "")
                        .trimmingCharacters(in: .whitespacesAndNewlines)
                    if !text.isEmpty {
                        // Same stamped line goes to disk and to the UI so they always match.
                        let stamped = "[\(timestampFormatter.string(from: Date()))] \(text)"
                        logger.append(stamped)
                        if let batch = uiThrottle.record(stamped) {
                            Task { @MainActor in self.state.markActivityBatch(batch.lines, count: batch.count) }
                        }
                    }
                }
            } else if n == 0 {
                closePort()
            } else {
                if errno == EAGAIN || errno == EWOULDBLOCK {
                    Thread.sleep(forTimeInterval: 0.05)
                } else {
                    closePort()
                }
            }
        }
        if fd >= 0 { close(fd); fd = -1 }
    }

    private func closePort() {
        if fd >= 0 { close(fd) }
        fd = -1
        Task { @MainActor in self.state.markDisconnected() }
        Thread.sleep(forTimeInterval: 0.5)
    }
}
