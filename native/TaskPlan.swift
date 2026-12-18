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
  func summary(_ locale: Locale) -> String {
    if source == "Role only" { return locale.ui("No plan published") }
    if estimated { return locale.ui("Estimated") }
    if closed { return locale.ui("%lld of %lld checked", done, steps.count) }
    return locale.ui("%lld of %lld done  ·  %lld left", done, steps.count, steps.count - done)
  }
  var active: [Step] { steps.filter { ["blocked", "in_progress"].contains($0.status) } }
  var pending: [Step] { steps.filter { $0.status == "pending" } }
}
