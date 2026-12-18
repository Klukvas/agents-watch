import SwiftUI

struct QuickLook: View {
  let monitor: Monitor
  @Environment(\.openWindow) private var openWindow
  @Environment(\.dismiss) private var dismiss

  var body: some View {
    VStack(alignment: .leading, spacing: 13) {
      HStack {
        Label("Agents Watch", systemImage: "waveform.path.ecg").font(.headline)
        Spacer()
        Button("Settings", systemImage: "gearshape") { open(true) }
          .labelStyle(.iconOnly).buttonStyle(.borderless)
      }
      if let report = monitor.report {
        HStack {
          Text("Running now").foregroundStyle(.secondary)
          Spacer()
          Text(report.count.formatted()).font(.title2.bold()).monospacedDigit().foregroundStyle(
            .teal)
        }
        if !report.counts.isEmpty {
          HStack(spacing: 16) {
            ForEach(report.counts.keys.sorted(), id: \.self) { key in
              Text("\(key.capitalized)  \(report.counts[key,default: 0])")
                .font(.callout).monospacedDigit()
            }
          }
        }
        if monitor.options.titles {
          ForEach(report.sessions.filter { !$0.idle }.prefix(5)) { session in
            VStack(alignment: .leading, spacing: 3) {
              ChatTitle(title: session.title, url: session.url)
              Text(report.plans.first { $0.id == session.id }?.current ?? session.status)
                .foregroundStyle(session.needs ? .orange : .secondary).lineLimit(1)
            }
          }
        }
        let visible = report.factory.issues.filter {
          monitor.options.limits || (!$0.id.hasPrefix("limit:") && !$0.id.hasPrefix("quota:"))
        }
        if !visible.isEmpty {
          Label("Needs attention · \(visible.count)", systemImage: "bell.badge")
            .foregroundStyle(.orange)
        }
        if monitor.options.limits {
          ForEach(report.limits.prefix(4)) { item in
            HStack {
              Text(item.name + " " + item.label)
              Spacer()
              Text(item.percent.map { "\(Int($0.rounded()))%" } ?? item.detail)
            }.font(.subheadline).foregroundStyle(.secondary)
          }
        }
      }
      if monitor.error { Text("Updates paused").foregroundStyle(.orange) }
      Divider()
      HStack {
        Button("Open dashboard") { open(false) }.buttonStyle(.borderedProminent)
        Spacer()
        Button("Quit") { NSApplication.shared.terminate(nil) }
      }
    }.padding(17).frame(width: 332)
  }
  private func open(_ preferences: Bool) {
    dismiss()
    openWindow(id: "overview")
    NSApp.activate(ignoringOtherApps: true)
    monitor.showPreferences = preferences
  }
}
