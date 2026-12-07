// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "mac_bench_monitor",
    platforms: [.macOS(.v14)],
    targets: [
        .systemLibrary(name: "CLibUSB", pkgConfig: "libusb-1.0"),
        .executableTarget(
            name: "mac_bench_monitor",
            dependencies: ["CLibUSB"],
            path: "Sources/mac_bench_monitor"
        )
    ]
)
