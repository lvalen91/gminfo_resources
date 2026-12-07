import Foundation

/// T1 (automotive Ethernet) observer: brings the chosen interface up with no address
/// (so the host never originates DHCP/RA/mDNS onto the vehicle network -- see
/// platform/ethernet_networking.md and hardware/bench/bench_setup.md's en12/vlan0
/// baseline) and runs a supervised `tcpdump` in promiscuous mode so every tagged
/// (VLAN 2 AVB/gPTP, VLAN 4 VCS/EOCM, VLAN 5 vehicle LAN, any other tag) and untagged
/// frame on the wire is observed, without needing a dedicated VLAN subinterface per tag.
/// A second tcpdump instance writes the full capture to a pcap file for later offline
/// analysis (same pattern as pibench's t1.capture.start on the Pi side). Needs root for
/// `ifconfig ... up` and for opening the BPF device; this app already runs elevated.
final class T1Channel: ObservableObject {
    let state: ChannelState
    @Published var interfaceName: String = ""
    @Published var captureRunning = false
    @Published var pcapPath: String = ""
    @Published var vlanCounts: [Int: Int] = [:]
    @Published var untaggedCount = 0

    private var textProcess: Process?
    private var pcapProcess: Process?
    private var presenceThread: Thread?
    private var presenceRunning = false
    private let captureDirBox: CaptureDirectoryBox
    private let uiThrottle = UIUpdateThrottle()
    private var pendingVlanCounts: [Int: Int] = [:]
    private var pendingUntagged = 0

    init(state: ChannelState, captureDir: CaptureDirectoryBox) {
        self.state = state
        self.captureDirBox = captureDir
    }

    // MARK: - Interface discovery

    /// Hardware ports from `networksetup -listallhardwareports` whose port name mentions
    /// USB + LAN/Ethernet (the T1-to-RJ45 media converter shows up as a plain USB NIC).
    static func discoverCandidateInterfaces() -> [(device: String, hardwarePort: String)] {
        guard let out = run("/usr/sbin/networksetup", ["-listallhardwareports"]) else { return [] }
        var results: [(String, String)] = []
        var currentPort: String?
        for line in out.split(separator: "\n", omittingEmptySubsequences: false) {
            if line.hasPrefix("Hardware Port: ") {
                currentPort = String(line.dropFirst("Hardware Port: ".count))
            } else if line.hasPrefix("Device: "), let port = currentPort {
                let device = String(line.dropFirst("Device: ".count))
                if port.localizedCaseInsensitiveContains("USB"),
                   port.localizedCaseInsensitiveContains("LAN") || port.localizedCaseInsensitiveContains("Ethernet") {
                    results.append((device, port))
                }
            }
        }
        return results
    }

    func autoSelectInterface() {
        if let first = T1Channel.discoverCandidateInterfaces().first {
            interfaceName = first.device
        }
    }

    // MARK: - Presence polling (getifaddrs, no subprocess)

    func startPresenceWatch() {
        guard !presenceRunning else { return }
        presenceRunning = true
        let t = Thread { [weak self] in self?.presenceLoop() }
        t.name = "T1Presence"
        presenceThread = t
        t.start()
    }

    func stopPresenceWatch() {
        presenceRunning = false
    }

    private func presenceLoop() {
        var lastPresent: Bool? = nil
        while presenceRunning {
            let iface = interfaceName
            let present = !iface.isEmpty && T1Channel.interfaceExists(iface)
            if present != lastPresent {
                lastPresent = present
                Task { @MainActor in
                    if present {
                        self.state.markConnectedIdle()
                    } else {
                        self.state.markDisconnected()
                        self.stopCaptureInternal()
                    }
                }
            }
            if !present && captureRunning {
                Task { @MainActor in self.stopCaptureInternal() }
            }
            Thread.sleep(forTimeInterval: 1.0)
        }
    }

    private static func interfaceExists(_ name: String) -> Bool {
        var addrs: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&addrs) == 0, let first = addrs else { return false }
        defer { freeifaddrs(first) }
        var p: UnsafeMutablePointer<ifaddrs>? = first
        while let cur = p {
            if String(cString: cur.pointee.ifa_name) == name { return true }
            p = cur.pointee.ifa_next
        }
        return false
    }

    // MARK: - Bring-up + capture

    func bringUp() -> Bool {
        guard !interfaceName.isEmpty else { return false }
        return T1Channel.run("/sbin/ifconfig", [interfaceName, "up"]) != nil
    }

    /// Creates a tagged VLAN sub-interface (mirrors the macOS baseline's `vlan0` recipe).
    /// Not needed for passive capture; exposed for the ADB/T1-config workflow.
    @discardableResult
    func createVLAN(tag: Int, address: String?) -> String? {
        guard !interfaceName.isEmpty,
              let created = T1Channel.run("/sbin/ifconfig", ["vlan", "create"])?
                  .trimmingCharacters(in: .whitespacesAndNewlines),
              !created.isEmpty else { return nil }
        guard T1Channel.run("/sbin/ifconfig", [created, "vlan", String(tag), "vlandev", interfaceName]) != nil
        else { return nil }
        var upArgs = [created]
        if let address, !address.isEmpty {
            let parts = address.split(separator: "/")
            if parts.count == 2 {
                upArgs += ["inet", String(parts[0]), "netmask", T1Channel.cidrToMask(Int(parts[1]) ?? 24)]
            }
        }
        upArgs.append("up")
        guard T1Channel.run("/sbin/ifconfig", upArgs) != nil else { return nil }
        return created
    }

    private static func cidrToMask(_ bits: Int) -> String {
        let mask: UInt32 = bits == 0 ? 0 : ~UInt32(0) << (32 - bits)
        return [24, 16, 8, 0].map { String((mask >> $0) & 0xff) }.joined(separator: ".")
    }

    func startCapture() {
        guard !captureRunning, !interfaceName.isEmpty else { return }
        _ = bringUp()
        let dir = captureDirBox.url
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let stamp = ISO8601DateFormatter().string(from: Date()).replacingOccurrences(of: ":", with: "-")
        let pcap = dir.appendingPathComponent("t1_\(stamp).pcap")
        pcapPath = pcap.path
        vlanCounts = [:]
        untaggedCount = 0

        let pcapP = Process()
        pcapP.executableURL = URL(fileURLWithPath: "/usr/sbin/tcpdump")
        pcapP.arguments = ["-i", interfaceName, "-w", pcap.path]
        try? pcapP.run()
        pcapProcess = pcapP

        let textP = Process()
        textP.executableURL = URL(fileURLWithPath: "/usr/sbin/tcpdump")
        textP.arguments = ["-i", interfaceName, "-nn", "-e", "-l", "-q"]
        let pipe = Pipe()
        textP.standardOutput = pipe
        textP.standardError = FileHandle.nullDevice
        let vlanRegex = try! NSRegularExpression(pattern: "vlan (\\d+)")
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard !data.isEmpty, let text = String(data: data, encoding: .utf8) else { return }
            for rawLine in text.split(separator: "\n") {
                let line = String(rawLine)
                self?.handleTcpdumpLine(line, vlanRegex: vlanRegex)
            }
        }
        textP.terminationHandler = { [weak self] _ in
            pipe.fileHandleForReading.readabilityHandler = nil
            Task { @MainActor in
                guard let self else { return }
                if self.captureRunning { self.stopCaptureInternal() }
            }
        }
        do {
            try textP.run()
            textProcess = textP
            captureRunning = true
        } catch {
            pcapP.terminate()
            pcapProcess = nil
        }
    }

    /// Called serially off the main actor by the tcpdump pipe's readabilityHandler (one
    /// dispatch source, so no concurrent callers). Tag counting happens here, unthrottled,
    /// into plain (non-@Published) locals; only the periodic flush touches @Published state.
    private func handleTcpdumpLine(_ line: String, vlanRegex: NSRegularExpression) {
        let range = NSRange(line.startIndex..., in: line)
        let detailTag: String
        if let m = vlanRegex.firstMatch(in: line, range: range),
           let r = Range(m.range(at: 1), in: line), let tag = Int(line[r]) {
            pendingVlanCounts[tag, default: 0] += 1
            detailTag = "VLAN \(tag)"
        } else {
            pendingUntagged += 1
            detailTag = "untagged"
        }
        guard let batch = uiThrottle.record(line) else { return }
        let vc = pendingVlanCounts
        let ut = pendingUntagged
        pendingVlanCounts = [:]
        pendingUntagged = 0
        Task { @MainActor in
            for (tag, count) in vc { self.vlanCounts[tag, default: 0] += count }
            self.untaggedCount += ut
            self.state.markActivityBatch(batch.lines, count: batch.count, detail: detailTag)
        }
    }

    func stopCapture() {
        stopCaptureInternal()
    }

    private func stopCaptureInternal() {
        textProcess?.terminate()
        pcapProcess?.terminate()
        textProcess = nil
        pcapProcess = nil
        captureRunning = false
    }

    // MARK: - subprocess helper

    private static func run(_ path: String, _ args: [String]) -> String? {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: path)
        p.arguments = args
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = FileHandle.nullDevice
        do {
            try p.run()
        } catch {
            return nil
        }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        guard p.terminationStatus == 0 else { return nil }
        return String(data: data, encoding: .utf8)
    }
}
