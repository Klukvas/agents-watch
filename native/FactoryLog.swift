import SwiftUI

struct FactoryLog: View {
  let factory: Factory
  @State private var segment = 0
  @State private var search = ""

  var body: some View {
    let changes = factory.changes.filter { matches($0.title + " " + $0.label) }
    let entries = factory.timeline.filter {
      (segment == 0 || (segment == 1 && $0.worker) || (segment == 2 && !$0.worker))
        && matches([$0.title, $0.project, $0.label, $0.detail].joined(separator: " "))
    }
    VStack(alignment: .leading, spacing: 15) {
      HStack {
        Text("Журнал фабрики").font(.title2.bold())
        Spacer()
        Text(factory.logging ? "30 дней" : "Запись выключена").foregroundStyle(.secondary)
      }
      Picker("Показать", selection: $segment) {
        Text("Запуски").tag(0)
        Text("Исполнители").tag(1)
        Text("Выпуск").tag(2)
        Text("Сессии").tag(3)
      }.pickerStyle(.segmented).labelsHidden()
      TextField("Задача, проект или результат", text: $search).textFieldStyle(.roundedBorder)
      if segment == 3 ? changes.isEmpty : entries.isEmpty {
        ContentUnavailableView(
          search.isEmpty ? "Пока нет событий" : "Совпадений нет",
          systemImage: "list.bullet.rectangle",
          description: Text(
            search.isEmpty
              ? "Новые события появятся при работе фабрики. Снимки планов и связи чатов доступны в «Сессиях»."
              : "Попробуйте другой запрос."))
      } else {
        ScrollView {
          LazyVStack(alignment: .leading, spacing: 12) {
            if segment == 3 {
              ForEach(changes) { event in
                LogHeading(title: event.title, time: event.time)
                Text(event.label).foregroundStyle(.secondary)
                Divider()
              }
            } else {
              ForEach(entries) { entry in
                LogEntry(entry: entry)
                Divider()
              }
            }
          }.padding(.trailing, 5)
        }
      }
    }.padding(22)
  }

  private func matches(_ text: String) -> Bool {
    search.isEmpty || text.localizedCaseInsensitiveContains(search)
  }
}

private struct LogHeading: View {
  let title: String
  let time: Double
  var body: some View {
    HStack(alignment: .top) {
      Text(title).bold().lineLimit(2).help(title)
      Spacer()
      Text(
        Date(timeIntervalSince1970: time), format: .dateTime.day().month(.twoDigits).hour().minute()
      )
      .foregroundStyle(.secondary).font(.subheadline).monospacedDigit().fixedSize()
    }
  }
}

private struct LogEntry: View {
  let entry: Factory.Entry
  private var color: Color {
    switch entry.state {
    case "done": .teal
    case "running": .blue
    case "changes", "unknown", "no quota": .orange
    default: .red
    }
  }
  var body: some View {
    VStack(alignment: .leading, spacing: 6) {
      LogHeading(title: entry.title, time: entry.time)
      Label(
        entry.label,
        systemImage: entry.state == "done"
          ? "checkmark.circle.fill"
          : entry.state == "running" ? "clock" : "exclamationmark.circle.fill"
      )
      .foregroundStyle(color).fontWeight(.medium)
      Text(
        [entry.title == entry.project ? "" : entry.project, entry.detail]
          .filter { !$0.isEmpty }.joined(separator: " · ")
      )
      .font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
      if !entry.url.isEmpty, let pr = URL(string: entry.url), let checks = URL(string: entry.checks)
      {
        HStack(spacing: 16) {
          Link("PR №\(pr.lastPathComponent) ↗", destination: pr)
          Link("Проверки ↗", destination: checks)
        }
      }
    }
  }
}
