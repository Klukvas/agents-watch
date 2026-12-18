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

  var estimated: Bool { source == "Типовой маршрут" || source == "Роль без плана" }
  var closed: Bool { state == "Готово" || state == "Итог" }
  var isLive: Bool { !closed && state != "Пауза" }
  var summary: String {
    if source == "Роль без плана" { return "План не опубликован" }
    if estimated { return "Ориентировочно" }
    if closed { return "Отмечено \(done) из \(steps.count)" }
    return "Готово \(done) из \(steps.count)  ·  Осталось \(steps.count - done)"
  }
  var active: [Step] { steps.filter { ["blocked", "in_progress"].contains($0.status) } }
  var pending: [Step] { steps.filter { $0.status == "pending" } }
}
