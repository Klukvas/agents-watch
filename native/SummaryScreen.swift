import SwiftUI

struct SummaryScreen: View {
  @Environment(\.locale) private var locale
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
          Text("Activity").font(.title2.bold())
          Spacer()
          Picker("Period", selection: $hours) {
            Text("2 h").tag(2)
            Text("8 h").tag(8)
            Text("24 h").tag(24)
          }.pickerStyle(.segmented).labelsHidden().fixedSize()
        }
        HStack(spacing: 10) {
          Figure(
            title: "Completed", value: recent.count(where: \.completed).formatted(), color: .teal)
          Figure(title: "Failures", value: failed.formatted(), color: failed > 0 ? .red : .primary)
          Figure(
            title: "Agent time",
            value: Report.duration(recent.reduce(0) { $0 + $1.seconds }, locale: locale))
        }.help("Based on completed runs and replies. Overlapping runs count separately.")
        if !issues.isEmpty {
          Text("Needs attention").font(.headline)
          ForEach(issues) { issue in
            Label(issue.title + " · " + issue.detail, systemImage: "exclamationmark.circle")
              .foregroundStyle(issue.severity > 1 ? Color.red : .orange)
          }
          Divider()
        }
        if !report.counts.isEmpty {
          Text("Sources").font(.headline)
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
                Text("Runs and replies in this period · \(finished)")
                  .font(.subheadline).foregroundStyle(.secondary)
              }
              Spacer()
              Text(count == 0 ? "Idle" : "Running · \(count)")
                .foregroundStyle(count == 0 ? Color.secondary : .teal)
            }
          }
        }
        if options.history && !recent.isEmpty {
          Divider()
          Text("Latest results").font(.headline)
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
            "Waiting for agents", systemImage: "waveform.path.ecg",
            description: Text(
              options.claude || options.codex || options.cursor
                ? "Start a task in a supported tool. The counter updates automatically."
                : "Enable at least one source in Settings."))
        }
      }.padding(22)
    }
  }
}
