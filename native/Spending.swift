import SwiftUI

struct Spending: View {
  @Environment(\.locale) private var locale
  let report: Report
  let showLimits: Bool
  @State private var span = 7
  @State private var group = 0

  var body: some View {
    let data = Consumption(report, days: span, group: group, locale: locale)
    ScrollView {
      LazyVStack(alignment: .leading, spacing: 15) {
        HStack {
          Text("Token usage").font(.title2.bold())
          Spacer()
          Picker("Period", selection: $span) {
            Text("Today").tag(1)
            Text("7 days").tag(7)
            Text("30 days").tag(30)
          }.labelsHidden().pickerStyle(.segmented).fixedSize()
        }
        HStack {
          Figure(
            title: "Recorded", value: data.total > 0 ? data.total.formatted() : "—", color: .teal)
          if report.hasFactory {
            Figure(title: "On fixes", value: data.fixes, color: .orange)
            Figure(title: "First pass", value: data.firstPass)
              .help(
                "Share of tasks that earned a PASS on the first check before fixes. Only confirmed verdicts count."
              )
          }
        }
        Text(data.coverage).font(.subheadline).foregroundStyle(.secondary)
        Picker("Group by", selection: $group) {
          Text("Projects").tag(0)
          Text("Tasks").tag(1)
          Text("Workers").tag(2)
        }.pickerStyle(.segmented).labelsHidden()
        if data.rows.isEmpty {
          Text("Waiting for the first readings").foregroundStyle(.secondary)
        }
        ForEach(data.rows, id: \.name) { row in
          VStack(spacing: 7) {
            HStack {
              Text(row.name).lineLimit(2).help(row.name)
              Spacer()
              Text(row.value.formatted()).bold().monospacedDigit()
            }
            ProgressView(value: Double(row.value), total: Double(data.total)).tint(.teal)
              .accessibilityLabel(row.name)
          }
        }
        if showLimits && report.limits.contains(where: { $0.percent != nil }) {
          Divider()
          Label("Limit forecast", systemImage: "gauge.with.dots.needle.67percent").font(.headline)
          if report.factory.forecasts.isEmpty {
            Text(
              "Forecasts need three readings with increasing usage over at least 30 minutes in the same window."
            )
            .foregroundStyle(.secondary)
          }
          ForEach(report.factory.forecasts, id: \.self) { value in Text(value) }
        }
        Text(
          "Providers count cached tokens differently. Chat usage starts with the first reading and counts increases since then."
        )
        .font(.footnote).foregroundStyle(.secondary)
      }.padding(22)
    }
  }
}

private struct Consumption {
  struct Row {
    let name: String
    let value: Int
  }
  let rows: [Row]
  let total: Int
  let fixes, firstPass, coverage: String

  init(_ report: Report, days: Int, group: Int, locale: Locale) {
    let calendar = Calendar.current
    let today = calendar.startOfDay(for: Date(timeIntervalSince1970: report.time))
    let since = (calendar.date(byAdding: .day, value: 1 - days, to: today) ?? today)
      .timeIntervalSince1970
    let runs = report.history.filter { $0.time >= since }
    let measured = runs.filter { $0.tokens > 0 }
    let meters = report.factory.meters.filter { $0.time >= since }
    var values: [String: Int] = [:]
    func add(_ project: String, _ title: String, _ provider: String, _ tokens: Int) {
      let key = group == 0 ? project : group == 1 ? title : provider
      values[key.isEmpty ? locale.ui("No project") : key, default: 0] += tokens
    }
    for r in measured { add(r.project, r.title, r.provider, r.tokens) }
    for m in meters { add(m.project, m.title, m.provider, m.tokens) }
    rows = values.map { Row(name: $0.key, value: $0.value) }.sorted {
      $0.value == $1.value ? $0.name < $1.name : $0.value > $1.value
    }
    total = values.values.reduce(0, +)
    let retries = runs.filter(\.fix)
    let spent = retries.reduce(0) { $0 + $1.tokens }
    fixes = spent > 0 ? spent.formatted() : "—"
    var initial: [String: Factory.Entry] = [:]
    for entry in report.factory.timeline where entry.verified {
      initial[entry.task] = entry
    }
    let sample = initial.values.filter { $0.time >= since && $0.round == 0 }
    let pass = sample.count(where: \.passed)
    firstPass =
      sample.isEmpty
      ? "—"
      : "\(Int((100.0 * Double(pass) / Double(sample.count)).rounded()))% · \(pass)/\(sample.count)"
    coverage =
      locale.ui(
        "Token counts available for %lld of %lld completed runs and replies. Chat readings · %lld.",
        measured.count, runs.count, meters.count)
      + (report.hasFactory
        ? " "
          + locale.ui(
            "Fixes with token counts · %lld/%lld.", retries.count(where: { $0.tokens > 0 }),
            retries.count)
        : "")
  }
}
