import SwiftUI

struct FactoryOverview: View {
  let report: Report
  let showLimits: Bool
  @State private var hours = 8
  private var factory: Factory { report.factory }

  var body: some View {
    let visible = factory.issues.filter {
      showLimits || (!$0.id.hasPrefix("limit:") && !$0.id.hasPrefix("quota:"))
    }
    let since = report.time - Double(hours * 3600)
    let history = report.history.filter { $0.time >= since }
    let recent = factory.timeline.filter { $0.time >= since }
    ScrollView {
      LazyVStack(alignment: .leading, spacing: 15) {
        HStack {
          Text("Что изменилось").font(.title2.bold())
          Spacer()
          Picker("Период", selection: $hours) {
            Text("2 ч").tag(2)
            Text("8 ч").tag(8)
            Text("Сутки").tag(24)
          }.pickerStyle(.segmented).labelsHidden().fixedSize()
        }
        HStack(spacing: 10) {
          Figure(
            title: "Завершено", value: history.count(where: \.completed).formatted(), color: .teal)
          Figure(
            title: "Ошибки", value: history.count(where: \.failed).formatted(),
            color: history.contains(where: \.failed) ? .red : .primary)
          Figure(title: "Исправления", value: recent.count(where: \.fix).formatted())
          Figure(title: "Выложено", value: recent.count(where: \.deployed).formatted())
        }.help(
          "Завершения и ошибки учитывают запуски и ответы в чатах. Исправления и успешные выкладки берутся из журнала фабрики."
        )
        if !factory.logging {
          Label("Внешний журнал фабрики приостановлен", systemImage: "pause.circle")
            .foregroundStyle(.orange)
        }
        if visible.isEmpty {
          Label("Нет сигналов, требующих внимания", systemImage: "checkmark.circle")
            .foregroundStyle(.secondary)
        } else {
          Text("Требует внимания · \(visible.count)").font(.headline)
          ForEach(visible) { item in
            HStack(spacing: 10) {
              Image(
                systemName: item.severity == 2
                  ? "exclamationmark.triangle.fill" : "info.circle.fill"
              )
              .foregroundStyle(
                item.severity == 2 ? Color.red : item.severity == 1 ? .orange : .blue)
              VStack(alignment: .leading, spacing: 3) {
                Text(item.title).bold().lineLimit(2).help(item.title)
                Text(item.detail).foregroundStyle(.secondary).textSelection(.enabled)
              }
              Spacer()
              if item.id.hasPrefix("ask:"), let url = URL(string: "claude://code/needs-input") {
                Link("Ответить", destination: url)
              }
            }
          }
        }
        Divider()
        Text("Задачи и исполнители").font(.title3.bold())
        if factory.tree.isEmpty {
          Text("Пока нет сессий фабрики с планом или исполнителями.").foregroundStyle(.secondary)
        }
        ForEach(factory.tree) { row in
          HStack(alignment: .top, spacing: 9) {
            Image(
              systemName: row.owner
                ? "point.3.connected.trianglepath.dotted"
                : row.level > 0 ? "arrow.turn.down.right" : "circle.dotted"
            )
            .foregroundStyle(row.owner ? Color.teal : .secondary).frame(width: 17)
            VStack(alignment: .leading, spacing: 3) {
              Text(row.title).fontWeight(row.owner ? .bold : .medium).lineLimit(2).help(row.title)
              Text(row.detail).font(.subheadline).foregroundStyle(.secondary).lineLimit(2).help(
                row.detail)
            }
          }.padding(.leading, CGFloat(min(6, row.level) * 19))
        }
      }.padding(22)
    }
  }
}

struct Figure: View {
  let title, value: String
  var color: Color = .primary
  var body: some View {
    VStack(alignment: .leading, spacing: 4) {
      Text(title).foregroundStyle(.secondary).font(.subheadline)
      Text(value).font(.title2.bold()).monospacedDigit().foregroundStyle(color)
    }.lineLimit(1).minimumScaleFactor(0.75)
      .frame(maxWidth: .infinity, alignment: .leading)
      .padding(11).background(.quaternary.opacity(0.45), in: .rect(cornerRadius: 10))
  }
}
