import Foundation

struct Overview {
  struct Day: Identifiable {
    let date: Date
    let count, failures: Int
    var id: Date { date }
  }

  let runs: [Report.Run]
  let days: [Day]
  let failures, completed, other: Int
  let duration: String

  init(_ report: Report, span: Int, query: String, onlyErrors: Bool, locale: Locale) {
    let cal = Calendar.current
    let today = cal.startOfDay(for: Date(timeIntervalSince1970: report.time))
    let dates = (0..<span).reversed().compactMap { cal.date(byAdding: .day, value: -$0, to: today) }
    let start = dates.first ?? today
    let matches = report.history.filter {
      $0.date >= start
        && (query.isEmpty || ($0.title + " " + $0.detail).localizedCaseInsensitiveContains(query))
    }
    let grouped = Dictionary(grouping: matches) { cal.startOfDay(for: $0.date) }
    days = dates.map { day in
      let rows = grouped[day] ?? []
      return Day(date: day, count: rows.count, failures: rows.count(where: \.failed))
    }
    failures = matches.count(where: \.failed)
    completed = matches.count(where: \.completed)
    other = matches.count - failures - completed
    duration = Report.duration(matches.reduce(0) { $0 + $1.seconds }, locale: locale)
    runs = onlyErrors ? matches.filter(\.failed) : matches
  }
}
