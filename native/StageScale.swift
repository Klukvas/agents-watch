import SwiftUI

struct StageScale: View {
  @Environment(\.locale) private var locale
  let plan: TaskPlan

  func tint(_ step: TaskPlan.Step) -> Color {
    switch step.status {
    case "completed": .teal
    case _ where plan.closed: .secondary.opacity(0.25)
    case "blocked": .red
    case "in_progress": plan.state == "In progress" ? .blue : .orange
    case "unknown": .secondary.opacity(0.4)
    default: .secondary.opacity(0.16)
    }
  }

  var body: some View {
    HStack(spacing: plan.steps.count > 16 ? 2 : 5) {
      ForEach(plan.steps) { step in
        Capsule()
          .fill(tint(step))
          .frame(maxWidth: .infinity)
          .help("\(step.id + 1). \(step.title)")
      }
    }
    .frame(height: 7)
    .accessibilityElement(children: .ignore)
    .accessibilityLabel("Progress")
    .accessibilityValue(plan.summary(locale) + ". " + plan.current)
  }
}
