import Foundation

struct Factory: Decodable, Sendable {
  let logging: Bool
  let issues: [Issue]
  let tree: [Row]
  let timeline: [Entry]
  let changes: [Change]
  let meters: [Meter]
  let forecasts: [String]

  struct Issue: Identifiable, Decodable {
    let id, title, detail: String
    let severity: Int
  }
  struct Row: Identifiable, Decodable {
    let id, title, detail: String
    let level: Int
    let owner: Bool
  }
  struct Entry: Identifiable, Decodable {
    let id, title, project, detail, state, label, url, checks, task: String
    let time: Double
    let worker, deployed, fix, passed, verified: Bool
    let round: Int
  }
  struct Change: Identifiable, Decodable {
    let id, title, label: String
    let time: Double
  }
  struct Meter: Decodable {
    let time: Double
    let title, project, provider: String
    let tokens: Int
  }
}
