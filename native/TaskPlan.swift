import Foundation

struct TaskPlan: Decodable, Identifiable {
  let id, title, source, state, current: String
  let done: Int
  let updated: Double
  let steps: [Step]

  struct Step: Decodable, Identifiable {
    let id: Int
    let title, status: String
  }

  var estimated: Bool { source == "Estimated workflow" || source == "Role only" }
  var closed: Bool { state == "Done" || state == "Closed" }
  var isLive: Bool { !closed && state != "Paused" }
  var summary: String {
    if source == "Role only" { return "No plan published" }
    if estimated { return "Estimated" }
    if closed { return "\(done) of \(steps.count) checked" }
    return "\(done) of \(steps.count) done  ·  \(steps.count - done) left"
  }
  var active: [Step] { steps.filter { ["blocked", "in_progress"].contains($0.status) } }
  var pending: [Step] { steps.filter { $0.status == "pending" } }
}
