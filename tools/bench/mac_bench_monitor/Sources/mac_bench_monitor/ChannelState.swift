import Foundation

enum ChannelStatus {
    case disconnected
    case connecting
    case idle      // open/attached, no traffic in the last ~1.5s
    case active    // traffic within the last ~1.5s
}

/// Per-channel UI state. All mutation happens on the main actor; the channel
/// managers (UART/CAN/T1) run their I/O loops on background threads and hop
/// to the main actor only to publish a line or a status change.
@MainActor
final class ChannelState: ObservableObject {
    @Published var status: ChannelStatus = .disconnected
    @Published var lines: [String] = []
    @Published var frameCount: Int = 0
    @Published var detail: String = ""

    private var lastActivity: Date = .distantPast
    private let maxLines = 1000

    func markConnecting() {
        status = .connecting
    }

    func markConnectedIdle() {
        if status == .connecting || status == .disconnected {
            status = .idle
        }
    }

    func markDisconnected() {
        status = .disconnected
        detail = ""
    }

    func markActivity(_ line: String? = nil, detail newDetail: String? = nil) {
        markActivityBatch(line.map { [$0] } ?? [], count: 1, detail: newDetail)
    }

    /// For channels that throttle UI updates at bus-traffic rates (see UIUpdateThrottle):
    /// one SwiftUI publish for `count` frames instead of one per frame.
    func markActivityBatch(_ newLines: [String], count: Int, detail newDetail: String? = nil) {
        guard count > 0 else { return }
        lastActivity = Date()
        frameCount += count
        status = .active
        if !newLines.isEmpty {
            lines.append(contentsOf: newLines)
            if lines.count > maxLines {
                lines.removeFirst(lines.count - maxLines)
            }
        }
        if let newDetail {
            detail = newDetail
        }
    }

    /// Called ~2x/sec from the UI timer to decay active -> idle after a quiet period.
    func decayIfQuiet() {
        guard status == .active else { return }
        if Date().timeIntervalSince(lastActivity) > 1.5 {
            status = .idle
        }
    }

    func reset() {
        lines.removeAll()
        frameCount = 0
        detail = ""
        status = .disconnected
    }
}
