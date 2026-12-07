import Darwin
import Foundation

/// The app runs as root (see BenchMonitorApp.reexecAsRootIfNeeded), so
/// FileManager.homeDirectoryForCurrentUser/NSHomeDirectory() resolve to /var/root, not the
/// person actually sitting at the keyboard. `sudo` sets SUDO_USER on the primary elevation
/// path, so resolve that account's real home via getpwnam; fall back to the root home only
/// if there's no SUDO_USER (e.g. the osascript admin-prompt fallback path).
func realUserHomeDirectory() -> URL {
    if let name = ProcessInfo.processInfo.environment["SUDO_USER"], !name.isEmpty,
       let pw = getpwnam(name) {
        return URL(fileURLWithPath: String(cString: pw.pointee.pw_dir))
    }
    return FileManager.default.homeDirectoryForCurrentUser
}

/// Coalesces per-frame UI updates into one ChannelState.markActivityBatch call every
/// `interval`, so a 500 kbit/s CAN bus (or a busy T1 tap) doesn't drive SwiftUI into
/// relaying out a text view on every single frame (confirmed as the actual CPU cost via
/// a `sample` profile during bench debugging -- the background I/O thread itself was
/// mostly idle in a blocking read; the main thread was the one pegged). Call `record` from
/// the channel's own single background I/O thread only; it is not thread-safe for
/// concurrent callers, by design, since no channel's decode path is itself concurrent.
final class UIUpdateThrottle {
    private let interval: TimeInterval
    private let maxLinesPerFlush: Int
    private var pendingLines: [String] = []
    private var pendingCount = 0
    private var lastFlush = Date.distantPast

    init(interval: TimeInterval = 0.1, maxLinesPerFlush: Int = 50) {
        self.interval = interval
        self.maxLinesPerFlush = maxLinesPerFlush
    }

    /// Records one event (optionally with a display line); returns a batch to publish when
    /// the flush interval has elapsed, else nil (keep accumulating).
    func record(_ line: String?) -> (lines: [String], count: Int)? {
        pendingCount += 1
        if let line {
            pendingLines.append(line)
            if pendingLines.count > maxLinesPerFlush {
                pendingLines.removeFirst(pendingLines.count - maxLinesPerFlush)
            }
        }
        guard Date().timeIntervalSince(lastFlush) >= interval else { return nil }
        return flush()
    }

    func flush() -> (lines: [String], count: Int)? {
        guard pendingCount > 0 else { return nil }
        let result = (lines: pendingLines, count: pendingCount)
        pendingLines = []
        pendingCount = 0
        lastFlush = Date()
        return result
    }
}

/// Thread-safe holder for the chosen capture directory: set from the UI on the main actor,
/// read from the UART/CAN/T1 background I/O threads.
final class CaptureDirectoryBox {
    private let lock = NSLock()
    private var _url: URL
    init(_ url: URL) { _url = url }
    var url: URL {
        get { lock.lock(); defer { lock.unlock() }; return _url }
        set { lock.lock(); defer { lock.unlock() }; _url = newValue }
    }
}

/// Appends lines to `<dir>/<prefix>_<timestamp>.log`, created lazily on first write. One file
/// per channel per capture directory (not per reconnect), so a UART/CAN drop-and-reattach
/// stays in one continuous log instead of fragmenting into many tiny files. When the capture
/// directory is changed from the UI, the next append closes the current file and starts a new
/// timestamped file in the newly chosen directory.
final class LineLogger {
    private let prefix: String
    private let dirBox: CaptureDirectoryBox
    private var handle: FileHandle?
    private var path: String?
    /// Directory the current `handle` was opened in (nil while no file is open).
    private var openedDir: URL?
    private var buffer = Data()
    private var lastFlush = Date()
    private let flushBytes = 16 * 1024
    private let flushInterval: TimeInterval = 1.0
    /// While no file can be opened, retry at most this often instead of on every line.
    private let openRetryInterval: TimeInterval = 1.0
    private var lastOpenAttempt = Date.distantPast
    /// Cap on data held in memory while no file is open; oldest data is dropped beyond this.
    private let maxPendingBytes = 4 * 1024 * 1024
    private var droppedBytes = 0

    init(prefix: String, directory: CaptureDirectoryBox) {
        self.prefix = prefix
        self.dirBox = directory
    }

    var currentPath: String? { path }

    /// Buffered: a one-syscall-per-frame write doesn't scale at bus-traffic rates (confirmed
    /// in a CPU sample under heavy CAN load), so lines accumulate and flush every ~16KB or ~1s,
    /// whichever comes first. Call flush() before relying on the file being fully up to date.
    func append(_ line: String) {
        let dir = dirBox.url.standardizedFileURL
        if handle != nil, openedDir != dir {
            // Capture folder changed since this file was opened: finish the old file with
            // what was logged while it was current, then switch to the new directory.
            flush()
            closeHandle()
        }
        if handle == nil, Date().timeIntervalSince(lastOpenAttempt) >= openRetryInterval {
            open(in: dir)
        }
        if let data = (line + "\n").data(using: .utf8) {
            buffer.append(data)
        }
        if handle == nil, buffer.count > maxPendingBytes {
            let excess = buffer.count - maxPendingBytes
            buffer.removeFirst(excess)
            droppedBytes += excess
        }
        if buffer.count >= flushBytes || Date().timeIntervalSince(lastFlush) >= flushInterval {
            flush()
        }
    }

    func flush() {
        guard let h = handle, !buffer.isEmpty else { return }
        do {
            try h.write(contentsOf: buffer)
        } catch {
            // e.g. external capture volume ejected/full. Keep the buffer and reopen on a
            // later append rather than raising (the legacy write(_:) raises an ObjC exception).
            logError("write to \(path ?? "?") failed: \(error.localizedDescription); will reopen")
            closeHandle()
            return
        }
        buffer.removeAll(keepingCapacity: true)
        lastFlush = Date()
    }

    private func closeHandle() {
        try? handle?.close()
        handle = nil
        openedDir = nil
    }

    private func open(in dir: URL) {
        lastOpenAttempt = Date()
        do {
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        } catch {
            logError("cannot create capture directory \(dir.path): \(error.localizedDescription)")
            return
        }
        let stamp = ISO8601DateFormatter().string(from: Date()).replacingOccurrences(of: ":", with: "-")
        let file = dir.appendingPathComponent("\(prefix)_\(stamp).log")
        guard FileManager.default.createFile(atPath: file.path, contents: nil) else {
            logError("cannot create \(file.path): \(String(cString: strerror(errno)))")
            return
        }
        guard let h = FileHandle(forWritingAtPath: file.path) else {
            logError("cannot open \(file.path) for writing: \(String(cString: strerror(errno)))")
            return
        }
        handle = h
        path = file.path
        openedDir = dir
        if droppedBytes > 0 {
            logError("dropped \(droppedBytes) bytes of \(prefix) log data while no capture file was open")
            droppedBytes = 0
        }
    }

    private func logError(_ message: String) {
        FileHandle.standardError.write(Data("LineLogger[\(prefix)]: \(message)\n".utf8))
    }
}
