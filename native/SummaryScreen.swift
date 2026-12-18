import SwiftUI

struct SummaryScreen: View {
  let report: Report
  let options: Options
  @State private var hours = 8

  var body: some View {
    let recent = report.history.filter { $0.time >= report.time - Double(hours * 3600) }
    let failed = recent.count(where: \.failed)
    let issues = report.factory.issues.filter {
      options.limits || (!$0.id.hasPrefix("limit:") && !$0.id.hasPrefix("quota:"))
    }
    ScrollView {
      LazyVStack(alignment: .leading, spacing: 16) {
        HStack {
          Text("Активность").font(.title2.bold())
          Spacer()
          Picker("Период", selection: $hours) {
            Text("2 ч").tag(2)
            Text("8 ч").tag(8)
            Text("Сутки").tag(24)
          }.pickerStyle(.segmented).labelsHidden().fixedSize()
        }
        HStack(spacing: 10) {
          Figure(
            title: "Завершено", value: recent.count(where: \.completed).formatted(), color: .teal)
          Figure(title: "Ошибки", value: failed.formatted(), color: failed > 0 ? .red : .primary)
          Figure(
            title: "Время агентов", value: Report.duration(recent.reduce(0) { $0 + $1.seconds }))
        }.help("По завершённым запускам и ответам. Время параллельной работы суммируется.")
        if !issues.isEmpty {
          Text("Требует внимания").font(.headline)
          ForEach(issues) { issue in
            Label(issue.title + " · " + issue.detail, systemImage: "exclamationmark.circle")
              .foregroundStyle(issue.severity > 1 ? Color.red : .orange)
          }
          Divider()
        }
        if !report.counts.isEmpty {
          Text("Источники").font(.headline)
          ForEach(report.counts.keys.sorted(), id: \.self) { source in
            let count = report.counts[source, default: 0]
            let finished = recent.count { $0.provider.lowercased() == source }
            HStack(spacing: 12) {
              Image(systemName: count > 0 ? "waveform.path.ecg" : "moon")
                .frame(width: 32, height: 32)
                .foregroundStyle(count > 0 ? Color.teal : .secondary)
                .background(.quaternary.opacity(0.5), in: .circle)
              VStack(alignment: .leading, spacing: 3) {
                Text(
                  source == "cursor"
                    ? "Cursor Agent CLI" : source == "claude" ? "Claude Code" : "Codex"
                ).bold()
                Text("Запусков и ответов за период · \(finished)")
                  .font(.subheadline).foregroundStyle(.secondary)
              }
              Spacer()
              Text(count == 0 ? "В покое" : "Работают · \(count)")
                .foregroundStyle(count == 0 ? Color.secondary : .teal)
            }
          }
        }
        if options.history && !recent.isEmpty {
          Divider()
          Text("Последние результаты").font(.headline)
          ForEach(recent.prefix(8)) { run in
            HStack(spacing: 10) {
              Image(
                systemName: run.failed
                  ? "exclamationmark.circle.fill"
                  : run.completed ? "checkmark.circle.fill" : "minus.circle"
              )
              .foregroundStyle(run.failed ? .red : run.completed ? .teal : .secondary)
              VStack(alignment: .leading, spacing: 3) {
                ChatTitle(title: run.title, url: run.url)
                Text(run.detail).font(.subheadline).foregroundStyle(.secondary).lineLimit(1)
              }
              Spacer()
              Text(run.date, style: .time).foregroundStyle(.secondary).monospacedDigit()
            }
          }
        } else if report.count == 0 && recent.isEmpty {
          ContentUnavailableView(
            "Жду запуска агентов", systemImage: "waveform.path.ecg",
            description: Text(
              options.claude || options.codex || options.cursor
                ? "Запусти задачу в Claude Code, Codex Desktop, codex exec или Cursor Agent CLI. Счётчик обновится автоматически."
                : "Включи хотя бы один источник в настройках."))
        }
      }.padding(22)
    }
  }
}
