import SwiftUI

struct PlanCard: View {
  let plan: TaskPlan
  @State private var expanded = false

  private var color: Color {
    switch plan.state {
    case "В работе": .blue
    case "Готово": .teal
    case "Блокировка": .red
    case "Пауза", "Ждёт ответа": .orange
    default: .secondary
    }
  }

  var body: some View {
    VStack(alignment: .leading, spacing: 10) {
      HStack(alignment: .firstTextBaseline, spacing: 12) {
        Text(plan.title).font(.title3.bold()).textSelection(.enabled).fixedSize(
          horizontal: false, vertical: true)
        Spacer(minLength: 0)
        Text(plan.state).foregroundStyle(color).bold()
      }
      HStack {
        Text(plan.source)
        if !plan.estimated {
          Text(
            Date(timeIntervalSince1970: plan.updated),
            format: .dateTime.day().month(.twoDigits).hour().minute())
        }
        Spacer()
        Text(plan.summary).monospacedDigit()
      }.font(.subheadline).foregroundStyle(.secondary)
      StageScale(plan: plan)
      if !plan.closed {
        if !plan.active.isEmpty || plan.current != "Следующий шаг" {
          let prefix = plan.state == "Пауза" ? "Последний этап" : "Сейчас"
          Label(
            "\(prefix) · \(plan.current)",
            systemImage: plan.state == "Пауза" ? "pause.circle.fill" : "arrow.right.circle.fill"
          )
          .foregroundStyle(color).bold()
          ForEach(plan.active) { step in
            if step.title != plan.current {
              Text("По плану · " + step.title).fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
            }
          }
        }
        if let next = plan.pending.first {
          Text("Далее · " + next.title).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
        }
        if plan.estimated {
          Text(
            plan.source == "Роль без плана"
              ? "По роли нельзя определить остальные шаги."
              : "Этап определён по процессу. Порядок следующих шагов может измениться."
          )
          .foregroundStyle(.secondary).font(.footnote)
        }
      } else if plan.done < plan.steps.count {
        Text("Сессия подвела итог. Часть шагов осталась без отметки.")
          .foregroundStyle(.secondary).font(.subheadline)
      }
      DisclosureGroup("Все этапы", isExpanded: $expanded) {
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
      Image(systemName: "checkmark.circle.fill").foregroundStyle(.teal).accessibilityLabel("Готово")
    case _ where plan.closed:
      Image(systemName: "minus.circle").foregroundStyle(.secondary).accessibilityLabel(
        "Нет отметки")
    case "blocked":
      Image(systemName: "exclamationmark.circle.fill").foregroundStyle(.red).accessibilityLabel(
        "Блокировка")
    case "in_progress":
      Image(systemName: "arrow.right.circle.fill").foregroundStyle(color).accessibilityLabel(
        plan.state)
    case "unknown":
      Image(systemName: "questionmark.circle").foregroundStyle(.secondary).accessibilityLabel(
        "Не подтверждено")
    default: Image(systemName: "circle").foregroundStyle(.secondary).accessibilityLabel("Впереди")
    }
  }
}
