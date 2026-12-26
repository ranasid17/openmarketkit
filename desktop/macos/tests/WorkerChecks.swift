import Foundation

@main @MainActor
enum WorkerChecks {
    static func wait(_ worker: Worker, _ expected: Worker.State) {
        let deadline = Date().addingTimeInterval(5)
        while worker.state != expected && Date() < deadline {
            RunLoop.current.run(until: Date().addingTimeInterval(0.01))
        }
        precondition(worker.state == expected, "Expected \(expected), got \(worker.state)")
    }

    static func main() throws {
        let binary = URL(fileURLWithPath: CommandLine.arguments[1])
        let worker = Worker(binary: binary, startTimeout: 1, stopNotice: 0.05)
        let ready = "READY http://127.0.0.1:51234"
        var openings = 0
        worker.onChange = { state in
            if case .ready = state { openings += 1 }
        }
        func waitReady() -> Worker.State {
            let deadline = Date().addingTimeInterval(5)
            while worker.state == .starting && Date() < deadline {
                RunLoop.current.run(until: Date().addingTimeInterval(0.01))
            }
            guard case .ready = worker.state else { fatalError("Healthy service did not start") }
            return worker.state
        }
        for invalid in ["http://localhost:8765", "http://127.0.0.1:3456@evil.invalid",
                        "https://127.0.0.1:1", "http://127.0.0.1:0", "http://127.0.0.1:65536",
                        "http://127.0.0.1:12/path", "http://127.0.0.1:123\nextra"] {
            precondition(workspaceAddress(Data("READY \(invalid)\n".utf8)) == nil)
        }
        func fake(_ behavior: String) throws {
            try ("#!/bin/sh\n" + behavior + "\n").write(to: binary, atomically: true, encoding: .utf8)
            try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: binary.path)
            worker.start()
        }

        worker.start()  // Missing binary
        wait(worker, .failed)
        try fake("echo 'READY https://example.org'\ncat >/dev/null")
        wait(worker, .failed)
        func fixture(_ mode: String) throws {
            try fake(#"exec /usr/bin/python3 "$(dirname "$0")/health.py" "# + mode)
        }
        for mode in ["absent", "bad", "malformed", "redirect", "error", "slow"] {
            try fixture(mode)
            wait(worker, .failed)
            precondition(openings == 0, "Opened workspace for \(mode)")
        }
        let redirected = binary.deletingLastPathComponent().appendingPathComponent("followed")
        precondition(!FileManager.default.fileExists(atPath: redirected.path), "Health request followed a redirect")
        try fixture("late")
        let marker = binary.deletingLastPathComponent().appendingPathComponent("pending")
        let deadline = Date().addingTimeInterval(3)
        while !FileManager.default.fileExists(atPath: marker.path) && Date() < deadline {
            RunLoop.current.run(until: Date().addingTimeInterval(0.01))
        }
        precondition(worker.state == .starting && FileManager.default.fileExists(atPath: marker.path))
        worker.stop()
        wait(worker, .idle)
        precondition(openings == 0)
        try fixture("crash")
        _ = waitReady()
        wait(worker, .failed)
        try fake("cat >/dev/null")  // No READY, times out and receives EOF
        wait(worker, .failed)
        try fixture("ok")
        let running = waitReady()
        worker.start() // Reopening must leave the same worker intact.
        precondition(worker.state == running)
        worker.stop()
        worker.stop()
        wait(worker, .waiting)
        wait(worker, .idle)
        try fake("echo '\(ready)'\ncat >/dev/null")
        worker.stop()  // Late readiness cannot reopen a closing workspace.
        wait(worker, .idle)
        precondition(openings == 2)
        print("Verified loopback handshake, HTTP health, timeout, retry, restart and graceful EOF.")
    }
}
