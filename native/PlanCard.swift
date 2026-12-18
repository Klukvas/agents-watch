import SwiftUI

struct PlanCard: View {
  @Environment(\.locale) private var locale
  let plan: TaskPlan
  @State private var expanded = false

  private var color: Color {
    switch plan.state {
    case "In progress": .blue
    case "Done": .teal
    case "Blocked": .red
    case "Paused", "Waiting for input": .orange
    default: .secondary
    }
  }

  var body: some View {
    VStack(alignment: .leading, spacing: 10) {
      HStack(alignment: .firstTextBaseline, spacing: 12) {
        Text(plan.title).font(.title3.bold()).textSelection(.enabled).fixedSize(
          horizontal: false, vertical: true)
        Spacer(minLength: 0)
        Text(LocalizedStringKey(plan.state)).foregroundStyle(color).bold()
      }
      HStack {
        Text(LocalizedStringKey(plan.source))
        if !plan.estimated {
          Text(
            Date(timeIntervalSince1970: plan.updated),
            format: .dateTime.day().month(.twoDigits).hour().minute())
        }
        Spacer()
        Text(plan.summary(locale)).monospacedDigit()
      }.font(.subheadline).foregroundStyle(.secondary)
      StageScale(plan: plan)
      if !plan.closed {
        if !plan.active.isEmpty || plan.current != locale.ui("Next step") {
          let prefix = locale.ui(plan.state == "Paused" ? "Last stage" : "Now")
          Label(
            "\(prefix) · \(plan.current)",
            systemImage: plan.state == "Paused" ? "pause.circle.fill" : "arrow.right.circle.fill"
          )
          .foregroundStyle(color).bold()
          ForEach(plan.active) { step in
            if step.title != plan.current {
              Text("Planned · \(step.title)").fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
            }
          }
        }
        if let next = plan.pending.first {
          Text("Next · \(next.title)").foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
        }
        if plan.estimated {
          Text(
            plan.source == "Role only"
              ? "The role alone cannot show the remaining steps."
              : "Stage inferred from a running process. Later steps may change."
          )
          .foregroundStyle(.secondary).font(.footnote)
        }
      } else if plan.done < plan.steps.count {
        Text("Session closed. Some steps were left unchecked.")
          .foregroundStyle(.secondary).font(.subheadline)
      }
      DisclosureGroup("All stages", isExpanded: $expanded) {
        VStack(alignment: .leading, spacing: 10) {
          ForEach(plan.steps) { step in
            HStack(alignment: .firstTextBaseline, spacing: 10) {
              icon(step).frame(width: 14)
              Text("\(step.id + 1). \(step.title)").textSelection(.enabled)
                .fixedSize(horizontal: false, vertical: true)
              Spacer(minLength: 0)
            }
          }
        }.padding(.top, 8).frame(maxWidth: .infinity, alignment: .leading)
      }
    }
    .padding(16)
    .background(.background, in: .rect(cornerRadius: 16))
    .overlay(RoundedRectangle(cornerRadius: 16).stroke(.quaternary))
  }

  @ViewBuilder private func icon(_ step: TaskPlan.Step) -> some View {
    switch step.status {
    case "completed":
      Image(systemName: "checkmark.circle.fill").foregroundStyle(.teal).accessibilityLabel("Done")
    case _ where plan.closed:
      Image(systemName: "minus.circle").foregroundStyle(.secondary).accessibilityLabel(
        "Unchecked")
    case "blocked":
      Image(systemName: "exclamationmark.circle.fill").foregroundStyle(.red).accessibilityLabel(
        "Blocked")
    case "in_progress":
      Image(systemName: "arrow.right.circle.fill").foregroundStyle(color).accessibilityLabel(
        locale.ui(plan.state))
    case "unknown":
      Image(systemName: "questionmark.circle").foregroundStyle(.secondary).accessibilityLabel(
        "Unconfirmed")
    default: Image(systemName: "circle").foregroundStyle(.secondary).accessibilityLabel("Upcoming")
    }
  }
}
