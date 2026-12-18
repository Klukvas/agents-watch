import Charts
import SwiftUI

struct History: View {
  @Environment(\.locale) private var locale
  let report: Report
  @State private var span = 7
  @State private var query = ""
  @State private var errors = false
  @State private var selectedDay: Date?

  var body: some View {
    let data = Overview(report, span: span, query: query, onlyErrors: errors, locale: locale)
    VStack(alignment: .leading, spacing: 16) {
      HStack {
        Text("Run history").font(.title2.bold())
        Spacer()
        Picker("Period", selection: $span) {
          Text("Today").tag(1)
          Text("7 days").tag(7)
          Text("30 days").tag(30)
        }.labelsHidden().pickerStyle(.segmented).fixedSize()
      }
      HStack(spacing: 24) {
        metric("Completed", data.completed.formatted(), .teal)
        metric("Failures", data.failures.formatted(), data.failures > 0 ? .red : .primary)
        metric("Other", data.other.formatted(), .secondary)
          .help("Interrupted, out of quota or missing a confirmed result")
        metric("Agent time", data.duration, .primary)
      }
      if span > 1 {
        Chart(data.days) { day in
          BarMark(
            x: .value("Date", day.date, unit: .day),
            y: .value("No failure", day.count - day.failures)
          )
          .foregroundStyle(.teal.gradient)
          BarMark(
            x: .value("Date", day.date, unit: .day),
            y: .value("Failures", day.failures)
          ).foregroundStyle(.red)
        }
        .chartXSelection(value: $selectedDay)
        .chartOverlay { _ in
          if let selectedDay,
            let day = data.days.first(where: {
              Calendar.current.isDate($0.date, inSameDayAs: selectedDay)
            })
          {
            HStack(spacing: 6) {
              Text(day.date, format: .dateTime.day().month(.twoDigits))
              Text("·  Total \(day.count)  ·  Failures \(day.failures)")
            }
            .padding(6).background(.regularMaterial, in: .rect(cornerRadius: 8))
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
            .allowsHitTesting(false)
          }
        }
        .chartXAxis {
          AxisMarks(values: .stride(by: .day, count: span == 7 ? 1 : 5)) {
            AxisValueLabel(format: .dateTime.day().month(.twoDigits))
          }
        }
        .chartYAxis { AxisMarks(position: .leading, values: .automatic(desiredCount: 4)) }
        .frame(height: 110)
        .onChange(of: span) { selectedDay = nil }
        .help("Runs by completion date. Red indicates failures.")
      }
      HStack {
        TextField("Chat, project, role or model", text: $query)
          .textFieldStyle(.roundedBorder)
        Menu("Filters", systemImage: "line.3.horizontal.decrease") {
          Button("Clear filters") {
            query = ""
            errors = false
          }
          Divider()
          ForEach(["Project", "Model", "Role"], id: \.self) { name in
            Menu(locale.ui(name)) {
              ForEach(suggestions(name), id: \.self) { value in
                Button(value) { query = value }
              }
            }
          }
        }
        .labelStyle(.iconOnly).fixedSize().help("Choose project, model or role")
        Toggle("Failures only", isOn: $errors).toggleStyle(.button)
      }
      if data.runs.isEmpty {
        ContentUnavailableView(
          errors ? "No failures" : "No runs",
          systemImage: errors ? "checkmark.circle" : "magnifyingglass")
      } else {
        ScrollView {
          LazyVStack(alignment: .leading, spacing: 10) {
            ForEach(data.runs) { run in
              HStack(spacing: 12) {
                Image(
                  systemName: run.failed
                    ? "exclamationmark.circle.fill"
                    : run.completed ? "checkmark.circle.fill" : "minus.circle"
                )
                .foregroundStyle(run.failed ? .red : run.completed ? .teal : .secondary)
                .accessibilityLabel(run.result).help(run.result)
                VStack(alignment: .leading, spacing: 4) {
                  ChatTitle(title: run.title, url: run.url)
                  Text(run.detail).font(.subheadline).foregroundStyle(.secondary).lineLimit(1).help(
                    run.detail)
                }
                Spacer()
                VStack(alignment: .trailing, spacing: 4) {
                  Text(run.date, format: .dateTime.day().month(.twoDigits).hour().minute())
                  Text(run.completed ? Report.duration(run.seconds, locale: locale) : run.result)
                    .foregroundStyle(run.failed ? .red : .secondary)
                }.font(.subheadline).monospacedDigit().fixedSize()
              }
              Divider()
            }
          }.padding(.trailing, 6)
        }
      }
      Text(
        "Other includes interrupted runs, quota limits and missing results. Chat replies count separately. Agent time is cumulative."
      )
      .font(.footnote).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }.padding(22)
  }

  private func suggestions(_ name: String) -> [String] {
    let values = report.history.map { row in
      switch name {
      case "Project": row.project
      case "Model": row.model
      default: row.role
      }
    }
    return Set(values.filter { !$0.isEmpty && $0 != "-" }).sorted()
  }

  private func metric(_ name: String, _ value: String, _ color: Color) -> some View {
    VStack(alignment: .leading, spacing: 4) {
      Text(LocalizedStringKey(name)).foregroundStyle(.secondary)
      Text(value).font(.title.bold()).monospacedDigit().foregroundStyle(color)
    }
  }
}
