import SwiftUI

struct Workspace: View {
  let report: Report
  let options: Options
  @State private var section = 0

  var body: some View {
    VStack(spacing: 0) {
      Picker("Раздел", selection: $section) {
        Text(report.hasFactory ? "Фабрика" : "Обзор").tag(0)
        if report.hasFactory || !report.plans.isEmpty { Text("Этапы").tag(1) }
        if report.hasFactory { Text("Журнал").tag(2) }
        if options.tokens { Text("Расход").tag(3) }
        if options.history { Text("История").tag(4) }
      }
      .pickerStyle(.segmented).labelsHidden()
      .padding(.horizontal, 22).padding(.top, 16)
      switch section {
      case 1: Plans(report: report)
      case 2: FactoryLog(factory: report.factory)
      case 3: Spending(report: report, showLimits: options.limits)
      case 4: History(report: report)
      default:
        if report.hasFactory {
          FactoryOverview(report: report, showLimits: options.limits)
        } else {
          SummaryScreen(report: report, options: options)
        }
      }
    }
    .onChange(of: [
      true, report.hasFactory || !report.plans.isEmpty, report.hasFactory, options.tokens,
      options.history,
    ]) { _, visible in
      if !visible[section] { section = 0 }
    }
  }
}
