import Foundation
import Observation
import UserNotifications

@MainActor @Observable
final class Monitor {
  private(set) var report: Report?
  private(set) var error = false
  private var updating = false
  private var pending = false
  var showPreferences = false
  var language = AppLanguage(defaults: .standard) {
    didSet {
      UserDefaults.standard.set(language.rawValue, forKey: AppLanguage.preferenceKey)
      updateLanguage()
    }
  }
  private(set) var languageCode = AppLanguage(defaults: .standard).resolve()
  var locale: Locale { Locale(identifier: languageCode) }

  func updateLanguage() {
    let code = language.resolve()
    guard code != languageCode else { return }
    languageCode = code
    Task { await refresh() }
  }

  var options: Options {
    didSet {
      if let encoded = try? JSONEncoder().encode(options) {
        UserDefaults.standard.set(encoded, forKey: "display")
      }
      if oldValue.arguments != options.arguments {
        Task { await refresh() }
      }
    }
  }

  init() {
    let saved = UserDefaults.standard.data(forKey: "display")
    options = saved.flatMap { try? JSONDecoder().decode(Options.self, from: $0) } ?? Options()
    Task { [weak self] in
      let changes = NotificationCenter.default.notifications(
        named: NSLocale.currentLocaleDidChangeNotification)
      for await _ in changes.map({ _ in () }) {
        guard let self else { return }
        self.updateLanguage()
      }
    }
    Task { [weak self] in
      while self != nil && !Task.isCancelled {
        await self?.refresh()
        try? await Task.sleep(for: .seconds(self?.options.seconds ?? 5))
      }
    }
  }

  func refresh() async {
    if updating {
      pending = true
      return
    }
    updating = true
    defer { updating = false }
    repeat {
      pending = false
      let args = options.arguments
      let code = languageCode
      do {
        let fresh = try await Self.fetch(args, language: code)
        guard args == options.arguments, code == languageCode else {
          pending = true
          continue
        }
        let previous = report
        report = fresh
        error = false
        if let previous, options.notify {
          await alerts(fresh, after: previous)
        }
      } catch {
        self.error = true
      }
    } while pending
  }

  private func alerts(_ fresh: Report, after old: Report) async {
    let known = Set(old.factory.issues.map(\.id))
    let newIssues = fresh.factory.issues.filter { $0.severity > 0 && !known.contains($0.id) }
    let failed = fresh.history.filter { $0.failed && $0.time > old.time }
    let text: String
    if let item = newIssues.first {
      text = item.title + " · " + item.detail
    } else if let problem = failed.first {
      text = problem.title + " · " + problem.result
    } else {
      return
    }
    let content = UNMutableNotificationContent()
    content.title = "Agents Watch"
    content.body = String(text.prefix(160))
    try? await UNUserNotificationCenter.current().add(
      UNNotificationRequest(
        identifier: UUID().uuidString, content: content, trigger: nil))
  }

  @concurrent static func fetch(_ arguments: [String], language: String) async throws -> Report {
    guard let exe = Bundle.main.executableURL else { throw CocoaError(.fileNoSuchFile) }
    let process = Process()
    process.executableURL = exe.deletingLastPathComponent().appending(path: "WatchCollector")
    process.arguments = arguments
    process.environment = [
      "AGENTS_WATCH_LANGUAGE": language,
      "HOME": FileManager.default.homeDirectoryForCurrentUser.path,
      "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_CTYPE": "UTF-8",
    ]
    let pipe = Pipe()
    process.standardOutput = pipe
    process.standardInput = FileHandle.nullDevice
    process.standardError = FileHandle.nullDevice
    try process.run()
    let timeout = DispatchWorkItem { if process.isRunning { process.terminate() } }
    DispatchQueue.global().asyncAfter(deadline: .now() + 30, execute: timeout)
    defer { timeout.cancel() }
    let bytes = pipe.fileHandleForReading.readDataToEndOfFile()
    process.waitUntilExit()
    guard process.terminationStatus == 0 else { throw CocoaError(.fileReadUnknown) }
    return try JSONDecoder().decode(Report.self, from: bytes)
  }
}
