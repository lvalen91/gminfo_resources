import CLibUSB
import Foundation

/// Hardware listen-only CAN receiver for the CANable gs_usb adapter, talking directly to
/// libusb (macOS has no SocketCAN). Protocol/timing validated in
/// hardware/bench/bench_setup.md "CAN baseline and stability acceptance" and re-confirmed
/// live in tools/bench/bench_can/mac_can_listen.py:
///   1. MODE RESET (request 2, mode=0 flags=0)
///   2. HOST_FORMAT (request 0, 0x0000beef)
///   3. BITTIMING (request 1): prop_seg=1 phase_seg1=12 phase_seg2=2 sjw=1 brp=6
///      -> 500,000 bit/s @ 87.5% sample point from the adapter's 48 MHz clock
///   4. MODE START (request 2, mode=1 flags=0x11 = LISTEN_ONLY(0x01) | HW_TIMESTAMP(0x10))
///   5. drain bulk IN endpoint 0x81
/// This NEVER calls libusb_reset_device: that call wedged this exact adapter's control
/// endpoint into a permanent STALL during bench debugging and needed a physical
/// power-cycle to clear. On disconnect this only closes the handle and waits to reopen.
final class CANChannel {
    let state: ChannelState
    private let vid: UInt16 = 0x1d50
    private let pid: UInt16 = 0x606f
    private var ctx: OpaquePointer?
    private var handle: OpaquePointer?
    private var thread: Thread?
    private var running = false
    private let logger: LineLogger
    private let uiThrottle = UIUpdateThrottle()
    /// Host wall-clock reference stamp for each decoded line (local time, ms precision).
    /// Only used from the CANChannel read thread.
    private let lineTimeFormatter: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = .current
        f.dateFormat = "HH:mm:ss.SSS"
        return f
    }()
    /// gs_usb echo_id value the device uses for frames received from the bus. Any other
    /// value is the device echoing back a host-submitted transmit (TX) request.
    private static let echoIdRx: UInt32 = 0xFFFF_FFFF

    init(state: ChannelState, captureDir: CaptureDirectoryBox) {
        self.state = state
        self.logger = LineLogger(prefix: "can", directory: captureDir)
    }

    func start() {
        guard !running else { return }
        running = true
        let t = Thread { [weak self] in self?.loop() }
        t.name = "CANChannel"
        thread = t
        t.start()
    }

    func stop() {
        running = false
    }

    private func leU32(_ v: UInt32) -> [UInt8] {
        [UInt8(v & 0xff), UInt8((v >> 8) & 0xff), UInt8((v >> 16) & 0xff), UInt8((v >> 24) & 0xff)]
    }

    private func ctrlOut(_ breq: UInt8, _ data: [UInt8]) -> Bool {
        guard let h = handle else { return false }
        var buf = data
        let r = libusb_control_transfer(h, 0x41, breq, 0, 0, &buf, UInt16(buf.count), 2000)
        return r == Int32(buf.count)
    }

    /// MODE RESET -> HOST_FORMAT -> BITTIMING -> MODE START(listen-only|hw-timestamp).
    private func configureListenOnly() -> Bool {
        guard ctrlOut(2, leU32(0) + leU32(0)) else { return false }                 // MODE RESET
        guard ctrlOut(0, leU32(0x0000_beef)) else { return false }                  // HOST_FORMAT
        var bt: [UInt8] = []
        for v: UInt32 in [1, 12, 2, 1, 6] { bt += leU32(v) }                        // prop,phase1,phase2,sjw,brp
        guard ctrlOut(1, bt) else { return false }                                  // BITTIMING
        guard ctrlOut(2, leU32(1) + leU32(0x11)) else { return false }              // MODE START listen-only+ts
        return true
    }

    private func teardown() {
        if let h = handle {
            _ = ctrlOut(2, leU32(0) + leU32(0))  // MODE RESET on the way out, never reset_device
            libusb_release_interface(h, 0)
            libusb_close(h)
        }
        handle = nil
    }

    private func loop() {
        guard libusb_init(&ctx) == 0 else {
            Task { @MainActor in self.state.markDisconnected() }
            return
        }
        defer { libusb_exit(ctx) }

        while running {
            if handle == nil {
                Task { @MainActor in self.state.markConnecting() }
                guard let h = libusb_open_device_with_vid_pid(ctx, vid, pid) else {
                    Thread.sleep(forTimeInterval: 1.0)
                    continue
                }
                guard libusb_claim_interface(h, 0) == 0 else {
                    libusb_close(h)
                    Thread.sleep(forTimeInterval: 1.0)
                    continue
                }
                handle = h
                guard configureListenOnly() else {
                    teardown()
                    Task { @MainActor in self.state.markDisconnected() }
                    Thread.sleep(forTimeInterval: 1.0)
                    continue
                }
                Task { @MainActor in
                    self.state.markConnectedIdle()
                    self.state.detail = "500 kbit/s listen-only"
                }
            }
            readOneFrame()
        }
        teardown()
    }

    private func readOneFrame() {
        guard let h = handle else { return }
        var buf = [UInt8](repeating: 0, count: 72)
        var transferred: Int32 = 0
        let r = libusb_bulk_transfer(h, 0x81, &buf, Int32(buf.count), &transferred, 500)
        if r == 0, transferred > 0 {
            decode(Array(buf[0..<Int(transferred)]))
        } else if r == LIBUSB_ERROR_TIMEOUT.rawValue {
            return
        } else if r == LIBUSB_ERROR_NO_DEVICE.rawValue || r == LIBUSB_ERROR_IO.rawValue
                    || r == LIBUSB_ERROR_PIPE.rawValue {
            teardown()
            Task { @MainActor in self.state.markDisconnected() }
            Thread.sleep(forTimeInterval: 0.5)
        }
    }

    /// gs_host_frame, classic (non-FD) with HW_TIMESTAMP negotiated:
    /// echo_id(4) can_id(4) dlc(1) channel(1) flags(1) reserved(1) data(8) [timestamp_us(4)]
    private func decode(_ b: [UInt8]) {
        guard b.count >= 20 else { return }
        let stamp = lineTimeFormatter.string(from: Date())
        let echoId = UInt32(b[0]) | UInt32(b[1]) << 8 | UInt32(b[2]) << 16 | UInt32(b[3]) << 24
        let direction = echoId == Self.echoIdRx ? "RX" : "TX"
        let canIdRaw = UInt32(b[4]) | UInt32(b[5]) << 8 | UInt32(b[6]) << 16 | UInt32(b[7]) << 24
        let dlc = min(Int(b[8]), 8)
        let isExt = (canIdRaw & 0x8000_0000) != 0
        let isErr = (canIdRaw & 0x2000_0000) != 0
        let id = canIdRaw & (isExt ? 0x1FFF_FFFF : 0x7FF)
        let dataEnd = min(12 + dlc, b.count)
        let hex = b[12..<dataEnd].map { String(format: "%02x", $0) }.joined()
        let line = String(format: "[%@] %@ id=%03x%@ dlc=%d data=%@%@",
                           stamp, direction, id, isExt ? "x" : "", dlc, hex, isErr ? " ERR" : "")
        logger.append(line)
        if let batch = uiThrottle.record(line) {
            Task { @MainActor in self.state.markActivityBatch(batch.lines, count: batch.count) }
        }
    }
}
