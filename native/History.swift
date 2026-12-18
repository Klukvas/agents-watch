import Charts
import SwiftUI

struct History: View {
  let report: Report
  @State private var span = 7
  @State private var query = ""
  @State private var errors = false
  @State private var selectedDay: Date?

  var body: some View {
    let data = Overview(report, span: span, query: query, onlyErrors: errors)
    VStack(alignment: .leading, spacing: 16) {
      HStack {
        Text("История запусков").font(.title2.bold())
        Spacer()
        Picker("Период", selection: $span) {
          Text("Сегодня").tag(1)
          Text("7 дней").tag(7)
          Text("30 дней").tag(30)
        }.labelsHidden().pickerStyle(.segmented).fixedSize()
      }
      HStack(spacing: 24) {
        metric("Завершено", data.completed.formatted(), .teal)
        metric("Ошибки", data.failures.formatted(), data.failures > 0 ? .red : .primary)
        metric("Прочие", data.other.formatted(), .secondary)
          .help("Прерванные, без квоты или без подтверждённого результата")
        metric("Время агентов", data.duration, .primary)
      }
      if span > 1 {
        Chart(data.days) { day in
          BarMark(
            x: .value("Дата", day.date, unit: .day),
            y: .value("Без ошибки", day.count - day.failures)
          )
          .foregroundStyle(.teal.gradient)
          BarMark(
            x: .value("Дата", day.date, unit: .day),
            y: .value("Ошибки", day.failures)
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
              Text("·  Всего \(day.count)  ·  Ошибок \(day.failures)")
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
        .help("Все окончания запусков по дням. Красный сегмент обозначает ошибки.")
      }
      HStack {
        TextField("Чат, проект, роль или модель", text: $query)
          .textFieldStyle(.roundedBorder)
        Menu("Фильтры", systemImage: "line.3.horizontal.decrease") {
          Button("Сбросить фильтры") {
            query = ""
            errors = false
          }
          Divider()
          ForEach(["Проект", "Модель", "Роль"], id: \.self) { name in
            Menu(name) {
              ForEach(suggestions(name), id: \.self) { value in
                Button(value) { query = value }
              }
            }
          }
        }
        .labelStyle(.iconOnly).fixedSize().help("Выбрать проект, модель или роль")
        Toggle("Только ошибки", isOn: $errors).toggleStyle(.button)
      }
      if data.runs.isEmpty {
        ContentUnavailableView(
          errors ? "Ошибок нет" : "Нет запусков",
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
                  Text(run.completed ? Report.duration(run.seconds) : run.result)
                    .foregroundStyle(run.failed ? .red : .secondary)
                }.font(.subheadline).monospacedDigit().fixedSize()
              }
              Divider()
            }
          }.padding(.trailing, 6)
        }
      }
      Text(
        "В «Прочие» входят прерванные запуски, запуски без квоты и без результата. Ответы в чатах учитываются отдельно. Время агентов суммируется."
      )
      .font(.footnote).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }.padding(22)
  }

  private func suggestions(_ name: String) -> [String] {
    let values = report.history.map { row in
      switch name {
      case "Проект": row.project
      case "Модель": row.model
      default: row.role
      }
    }
    return Set(values.filter { !$0.isEmpty && $0 != "-" }).sorted()
  }

  private func metric(_ name: String, _ value: String, _ color: Color) -> some View {
    VStack(alignment: .leading, spacing: 4) {
      Text(name).foregroundStyle(.secondary)
      Text(value).font(.title.bold()).monospacedDigit().foregroundStyle(color)
    }
  }
}
