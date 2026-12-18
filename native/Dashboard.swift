import SwiftUI

struct Dashboard: View {
  @Bindable var monitor: Monitor
  var body: some View {
    Group {
      if let report = monitor.report {
        HStack(spacing: 0) {
          ScrollView { Activity(report: report, options: monitor.options) }
            .frame(minWidth: 270, idealWidth: 296, maxWidth: 330)
            .background(.bar)
          Divider()
          Workspace(report: report, options: monitor.options)
            .frame(minWidth: 545, maxWidth: .infinity)
        }
      } else if monitor.error {
        ContentUnavailableView(
          "Could not load data", systemImage: "exclamationmark.triangle",
          description: Text(
            "Copy the entire app to Applications and click Refresh."))
      } else {
        ProgressView("Loading data…")
      }
    }
    .frame(minWidth: 845, minHeight: 540)
    .toolbar {
      if monitor.error { Text("Updates paused").foregroundStyle(.orange) }
      if let report = monitor.report {
        Text(Date(timeIntervalSince1970: report.time), style: .time).foregroundStyle(.secondary)
      }
      Button("Refresh", systemImage: "arrow.clockwise") {
        Task { await monitor.refresh() }
      }.keyboardShortcut("r")
      Button("Settings", systemImage: "gearshape") { monitor.showPreferences = true }
    }
    .sheet(isPresented: $monitor.showPreferences) {
      Preferences(monitor: monitor).environment(\.locale, monitor.locale)
    }
  }
}
