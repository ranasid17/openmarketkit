import Foundation

/// The private stdout pipe is the only source of the workspace address.
/// Never open a URL provided by a stranger listening on a guessed port.
func workspaceAddress(_ line: Data) -> URL? {
    let prefix = "READY http://127.0.0.1:"
    guard line.count <= prefix.utf8.count + 6,
          let text = String(data: line, encoding: .ascii), text.hasPrefix(prefix),
          text.hasSuffix("\n"),
          let port = UInt16(text.dropFirst(prefix.count).dropLast()), port > 0,
          text == "\(prefix)\(port)\n" else { return nil }
    return URL(string: "http://127.0.0.1:\(port)")
}

private final class NoRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

@MainActor
final class Worker {
    enum State: Equatable {
        case idle, starting, ready(URL), stopping, waiting, failed
    }

    private(set) var state = State.idle {
        didSet { onChange(state) }
    }
    var onChange: (State) -> Void = { _ in }
    private let binary: URL
    private let startTimeout: TimeInterval
    private let stopNotice: TimeInterval
    private var child: Process?
    private var control: FileHandle?
    private var failure = false
    private var health: URLSession?

    init(binary: URL, startTimeout: TimeInterval = 60, stopNotice: TimeInterval = 30) {
        self.binary = binary
        self.startTimeout = startTimeout
        self.stopNotice = stopNotice
    }

    func start() {
        guard child == nil, state == .idle || state == .failed else { return }
        let process = Process()
        let input = Pipe()
        let output = Pipe()
        failure = false
        process.executableURL = binary
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        process.terminationHandler = { [weak self] finished in
            DispatchQueue.main.async { self?.exited(finished) }
        }
        do {
            try process.run()
        } catch {
            state = .failed
            return
        }
        child = process
        control = input.fileHandleForWriting
        state = .starting
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            var bytes = Data()
            while bytes.count < 64 && !bytes.contains(10) {
                let chunk = output.fileHandleForReading.availableData
                if chunk.isEmpty { break }
                bytes.append(chunk)
            }
            let url = workspaceAddress(bytes)
            DispatchQueue.main.async {
                guard let self, self.child === process, self.state == .starting else { return }
                if let url, process.isRunning {
                    self.checkHealth(url, process)
                } else {
                    self.stop(failed: true)
                }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + startTimeout) { [weak self, weak process] in
            guard let self, let process, self.child === process, self.state == .starting else { return }
            self.stop(failed: true)
        }
    }

    // Keep the original startup timer running until this same child answers.
    private func checkHealth(_ url: URL, _ process: Process) {
        let config = URLSessionConfiguration.ephemeral
        config.connectionProxyDictionary = [:]
        config.httpCookieStorage = nil
        config.urlCredentialStorage = nil
        config.urlCache = nil
        config.timeoutIntervalForResource = startTimeout
        let session = URLSession(configuration: config, delegate: NoRedirects(), delegateQueue: nil)
        health = session
        session.dataTask(with: url.appendingPathComponent("health")) { [weak self] data, response, error in
            let payload = data.flatMap { try? JSONDecoder().decode([String: String].self, from: $0) }
            let healthy = error == nil && (response as? HTTPURLResponse)?.statusCode == 200
                && payload == ["status": "ok"]
            DispatchQueue.main.async {
                guard let self, self.child === process, self.state == .starting else { return }
                self.cancelHealth()
                if healthy && process.isRunning {
                    self.state = .ready(url)
                } else {
                    self.stop(failed: true)
                }
            }
        }.resume()
    }

    private func cancelHealth() {
        health?.invalidateAndCancel()
        health = nil
    }

    func stop(failed: Bool = false) {
        guard let process = child, let control else { return }
        cancelHealth()
        failure = failed
        self.control = nil
        state = .stopping
        // A private pipe makes both a clean quit and an unexpected parent exit
        // visible as EOF. Never force-kill a worker that may still be saving.
        try? control.close()
        DispatchQueue.main.asyncAfter(deadline: .now() + stopNotice) { [weak self, weak process] in
            guard let self, let process, self.child === process else { return }
            self.state = .waiting
        }
    }

    private func exited(_ finished: Process) {
        guard child === finished else { return }
        cancelHealth()
        let clean = control == nil && !failure && finished.terminationStatus == 0
        child = nil
        control = nil
        state = clean ? .idle : .failed
    }
}
