// swift-tools-version:5.9
// Test host for the pure code in Shared/Sources. The app and the extension compile those
// files directly (see project.yml); this package only builds and tests them, without
// signing and without starting the app: swift test --package-path safari
import PackageDescription

let package = Package(
    name: "SWinyDLShared",
    platforms: [.macOS(.v14)],
    targets: [
        .target(name: "SWinyDLShared", path: "Shared/Sources"),
        .testTarget(
            name: "SWinyDLSharedTests",
            dependencies: ["SWinyDLShared"],
            path: "Tests/SharedTests"
        ),
    ],
    swiftLanguageVersions: [.v5]
)
