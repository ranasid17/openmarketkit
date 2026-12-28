import Foundation

/// Exercise the launcher's real health checks without opening a user's browser.
@main @MainActor
enum BundledWorker {
    static func main() {
        let worker = Worker(binary: URL(fileURLWithPath: CommandLine.arguments[1]))
        for _ in 1...2 {
            worker.start()
            let deadline = Date().addingTimeInterval(60)
            while worker.state == .starting && Date() < deadline {
                RunLoop.current.run(until: Date().addingTimeInterval(0.01))
            }
            guard case .ready = worker.state else {
                print("Bundled service did not become healthy")
                exit(1)
            }
            worker.stop()
            let shutdown = Date().addingTimeInterval(30)
            while worker.state == .stopping && Date() < shutdown {
                RunLoop.current.run(until: Date().addingTimeInterval(0.01))
            }
            guard worker.state == .idle else {
                print("Bundled service did not exit cleanly on EOF")
                exit(1)
            }
        }
        print("Verified Swift startup, health, quit and restart with the bundled service.")
    }
}
