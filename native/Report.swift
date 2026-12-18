import Foundation

struct Report: Decodable, Sendable {
  let time: Double
  let count, waiting: Int
  let warning: String
  let sessions: [Session]
  let plans: [TaskPlan]
  let history: [Run]
  let limits: [Limit]
  let factory: Factory
  let counts: [String: Int]
  let available: [String]
  let hasFactory, factoryInstalled: Bool

  struct Session: Decodable, Identifiable {
    let id, title, project, url, status, usage: String
    let needs, idle: Bool
    let nodes: [Agent]
  }

  struct Agent: Decodable, Identifiable {
    let id, provider, role, label, model, elapsed, state, usage: String
    let level: Int
  }

  struct Limit: Decodable, Identifiable {
    let name, label, detail: String
    let percent: Double?
    var quotaBlocked: Bool?
    var id: String { name + label + detail }
  }

  struct Run: Decodable, Identifiable {
    let id, provider, title, project, role, model, result, url: String
    let time, seconds: Double
    let failed, completed: Bool
    let tokens: Int
    let fix: Bool
    var date: Date { Date(timeIntervalSince1970: time) }
    var detail: String {
      [provider, role, project == title ? "" : project, model]
        .filter { !$0.isEmpty && $0 != "-" }.joined(separator: "  ·  ")
    }
  }

  static func duration(_ seconds: Double, locale: Locale) -> String {
    let m = Int(seconds) / 60
    if m == 0 { return locale.ui("%lld s", Int(seconds)) }
    if m < 60 { return locale.ui("%lld min", m) }
    return locale.ui("%lld h %lld min", m / 60, m % 60)
  }
}
