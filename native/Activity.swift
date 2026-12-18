import SwiftUI

struct Activity: View {
  let report: Report
  let options: Options
  @State private var showIdle = false

  var body: some View {
    let idle = report.sessions.filter(\.idle)
    let active = report.sessions.filter { !$0.idle }
    VStack(alignment: .leading, spacing: 16) {
      HStack {
        Label("Сейчас", systemImage: "waveform.path.ecg").font(.title2.bold())
        Spacer()
        Text(report.count.formatted()).font(.title.bold()).foregroundStyle(.teal)
      }
      if report.waiting > 0 {
        Label("Ждут ответа · \(report.waiting)", systemImage: "bubble.left.fill")
          .foregroundStyle(.orange).bold()
      }
      if !report.warning.isEmpty {
        Label(report.warning, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
      }
      if active.isEmpty && report.warning.isEmpty {
        Label("Нет активных запусков", systemImage: "moon").foregroundStyle(.secondary)
      }
      ForEach(active) { session in
        VStack(alignment: .leading, spacing: 7) {
          ChatTitle(title: session.title, url: session.url)
          Text(
            [session.project, session.status, options.tokens ? session.usage : ""].filter {
              !$0.isEmpty && !$0.hasPrefix("scratch-")
            }.joined(separator: " · ")
          )
          .font(.subheadline).foregroundStyle(session.needs ? .orange : .secondary)
          if let plan = report.plans.first(where: { $0.id == session.id }) {
            StageScale(plan: plan)
            Text(plan.current).font(.subheadline.bold()).foregroundStyle(.teal)
          }
          ForEach(session.nodes) { agent in
            VStack(alignment: .leading, spacing: 4) {
              HStack {
                Text(agent.provider).foregroundStyle(.teal).bold()
                Text(agent.role).lineLimit(1)
                Spacer()
                Text(agent.elapsed).monospacedDigit()
              }
              if agent.label != session.project && !agent.label.isEmpty {
                Text(agent.label).lineLimit(3)
              }
              Text(
                [agent.model, options.tokens ? agent.usage : ""].filter { !$0.isEmpty }.joined(
                  separator: " · ")
              )
              .foregroundStyle(.secondary).font(.subheadline)
              if let plan = report.plans.first(where: { $0.id == agent.id }) {
                StageScale(plan: plan)
                Text(plan.current).font(.subheadline.bold()).foregroundStyle(.teal)
              }
              if !agent.state.isEmpty { Text(agent.state).foregroundStyle(.orange) }
            }.padding(.leading, CGFloat(min(agent.level, 4)) * 8)
          }
        }
        Divider()
      }
      if !idle.isEmpty {
        DisclosureGroup("В покое · \(idle.count)", isExpanded: $showIdle) {
          ForEach(idle) { session in
            Text(session.title).lineLimit(2).frame(maxWidth: .infinity, alignment: .leading)
              .padding(.vertical, 4).help(session.project)
          }
        }
        .foregroundStyle(.secondary)
      }
      if options.limits && !report.limits.isEmpty {
        Divider()
        Label("Лимиты", systemImage: "gauge.with.dots.needle.67percent").font(.title3.bold())
        ForEach(report.limits) { limit in
          VStack(alignment: .leading, spacing: 5) {
            HStack {
              Text(limit.name).bold()
              Text(limit.label).foregroundStyle(.secondary)
              Spacer()
              if let pct = limit.percent { Text("\(Int(pct.rounded()))%").monospacedDigit() }
            }
            if let pct = limit.percent {
              ProgressView(value: min(pct, 100), total: 100)
                .tint(pct >= 90 ? .red : pct >= 75 ? .orange : .teal)
                .accessibilityLabel(limit.name + " " + limit.label)
            }
            Text(limit.detail).foregroundStyle(
              limit.detail.hasPrefix("нет квоты") ? .orange : .secondary
            )
            .font(.subheadline)
          }
        }
      }
    }.padding(20)
  }
}
