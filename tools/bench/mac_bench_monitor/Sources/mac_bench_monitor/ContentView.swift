import Combine
import SwiftUI

struct ContentView: View {
    @EnvironmentObject var app: AppState
    private let timer = Timer.publish(every: 0.5, on: .main, in: .common).autoconnect()

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text("Capture folder:").font(.caption)
                Text(app.captureDirectory.path)
                    .font(.caption).foregroundStyle(.secondary)
                    .lineLimit(1).truncationMode(.head)
                Spacer()
                Button("Choose…") { app.chooseCaptureDirectory() }.font(.caption)
            }
            .padding(.horizontal, 10).padding(.vertical, 6)
            Divider()
            HStack(alignment: .top, spacing: 0) {
                ChannelColumn(title: "UART (VIP console)", state: app.uartState) {
                    EmptyView()
                }
                Divider()
                ChannelColumn(title: "CAN (gs_usb, listen-only)", state: app.canState) {
                    EmptyView()
                }
                Divider()
                T1Column(t1: app.t1, t1State: app.t1State)
            }
        }
        .frame(minWidth: 1000, minHeight: 580)
        .onAppear { app.startAll() }
        .onReceive(timer) { _ in app.decayAll() }
    }
}

struct StatusDot: View {
    let status: ChannelStatus
    var color: Color {
        switch status {
        case .disconnected: return .gray
        case .connecting: return .yellow
        case .idle: return .blue
        case .active: return .green
        }
    }
    var body: some View {
        Circle().fill(color).frame(width: 10, height: 10)
    }
}

struct ChannelColumn<Extra: View>: View {
    let title: String
    @ObservedObject var state: ChannelState
    @ViewBuilder var extra: () -> Extra

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                StatusDot(status: state.status)
                Text(title).font(.headline)
                Spacer()
                Text("\(state.frameCount)").font(.caption).foregroundStyle(.secondary)
            }
            extra()
            if !state.detail.isEmpty {
                Text(state.detail).font(.caption2).foregroundStyle(.secondary).lineLimit(1)
            }
            LogView(lines: state.lines)
        }
        .padding(10)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

struct LogView: View {
    let lines: [String]
    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 1) {
                    ForEach(Array(lines.enumerated()), id: \.offset) { idx, line in
                        Text(line)
                            .font(.system(size: 11, design: .monospaced))
                            .textSelection(.enabled)
                            .id(idx)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .background(Color.black.opacity(0.03))
            .onChange(of: lines.count) { _, _ in
                if let last = lines.indices.last {
                    proxy.scrollTo(last, anchor: .bottom)
                }
            }
        }
    }
}

struct T1Column: View {
    @ObservedObject var t1: T1Channel
    @ObservedObject var t1State: ChannelState
    @State private var vlanTag: String = "2"
    @State private var vlanAddr: String = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                StatusDot(status: t1State.status)
                Text("T1 (automotive Ethernet)").font(.headline)
                Spacer()
                Text("\(t1State.frameCount)").font(.caption).foregroundStyle(.secondary)
            }
            HStack {
                Text("iface:").font(.caption)
                TextField("en16", text: $t1.interfaceName).font(.caption).frame(width: 70)
                Button("detect") { t1.autoSelectInterface() }.font(.caption)
                Spacer()
                Button(t1.captureRunning ? "Stop capture" : "Start capture") {
                    t1.captureRunning ? t1.stopCapture() : t1.startCapture()
                }
            }
            HStack(spacing: 10) {
                ForEach(t1.vlanCounts.keys.sorted(), id: \.self) { tag in
                    Text("VLAN \(tag): \(t1.vlanCounts[tag] ?? 0)").font(.caption2)
                }
                Text("untagged: \(t1.untaggedCount)").font(.caption2).foregroundStyle(.secondary)
            }
            if !t1.pcapPath.isEmpty {
                Text(t1.pcapPath).font(.caption2).foregroundStyle(.secondary).lineLimit(1)
                    .truncationMode(.head)
            }
            HStack {
                Text("VLAN create:").font(.caption2)
                TextField("tag", text: $vlanTag).font(.caption2).frame(width: 36)
                TextField("addr/cidr (optional)", text: $vlanAddr).font(.caption2).frame(width: 130)
                Button("create") {
                    if let tag = Int(vlanTag) { _ = t1.createVLAN(tag: tag, address: vlanAddr) }
                }.font(.caption2)
            }
            LogView(lines: t1State.lines)
        }
        .padding(10)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
