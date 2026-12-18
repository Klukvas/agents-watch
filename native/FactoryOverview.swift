import SwiftUI

struct FactoryOverview: View {
  let report: Report
  let showLimits: Bool
  @State private var hours = 8
  private var factory: Factory { report.factory }

  var body: some View {
    let visible = factory.issues.filter {
      showLimits || (!$0.id.hasPrefix("limit:") && !$0.id.hasPrefix("quota:"))
    }
    let since = report.time - Double(hours * 3600)
    let history = report.history.filter { $0.time >= since }
    let recent = factory.timeline.filter { $0.time >= since }
    ScrollView {
      LazyVStack(alignment: .leading, spacing: 15) {
        HStack {
          Text("Recent activity").font(.title2.bold())
          Spacer()
          Picker("Period", selection: $hours) {
            Text("2 h").tag(2)
            Text("8 h").tag(8)
            Text("24 h").tag(24)
          }.pickerStyle(.segmented).labelsHidden().fixedSize()
        }
        HStack(spacing: 10) {
          Figure(
            title: "Completed", value: history.count(where: \.completed).formatted(), color: .teal)
          Figure(
            title: "Failures", value: history.count(where: \.failed).formatted(),
            color: history.contains(where: \.failed) ? .red : .primary)
          Figure(title: "Fixes", value: recent.count(where: \.fix).formatted())
          Figure(title: "Deployed", value: recent.count(where: \.deployed).formatted())
        }.help(
          "Completed runs and failures include chat replies. Fixes and deployments come from the factory log."
        )
        if !factory.logging {
          Label("External logging paused", systemImage: "pause.circle")
            .foregroundStyle(.orange)
        }
        if visible.isEmpty {
          Label("Nothing needs attention", systemImage: "checkmark.circle")
            .foregroundStyle(.secondary)
        } else {
          Text("Needs attention · \(visible.count)").font(.headline)
          ForEach(visible) { item in
            HStack(spacing: 10) {
              Image(
                systemName: item.severity == 2
                  ? "exclamationmark.triangle.fill" : "info.circle.fill"
              )
              .foregroundStyle(
                item.severity == 2 ? Color.red : item.severity == 1 ? .orange : .blue)
              VStack(alignment: .leading, spacing: 3) {
                Text(item.title).bold().lineLimit(2).help(item.title)
                Text(item.detail).foregroundStyle(.secondary).textSelection(.enabled)
              }
              Spacer()
              if item.id.hasPrefix("ask:"), let url = URL(string: "claude://code/needs-input") {
                Link("Reply", destination: url)
              }
            }
          }
        }
        Divider()
        Text("Tasks and workers").font(.title3.bold())
        if factory.tree.isEmpty {
          Text("No sessions with a plan or active workers yet.").foregroundStyle(.secondary)
        }
        ForEach(factory.tree) { row in
          HStack(alignment: .top, spacing: 9) {
            Image(
              systemName: row.owner
                ? "point.3.connected.trianglepath.dotted"
                : row.level > 0 ? "arrow.turn.down.right" : "circle.dotted"
            )
            .foregroundStyle(row.owner ? Color.teal : .secondary).frame(width: 17)
            VStack(alignment: .leading, spacing: 3) {
              Text(row.title).fontWeight(row.owner ? .bold : .medium).lineLimit(2).help(row.title)
              Text(row.detail).font(.subheadline).foregroundStyle(.secondary).lineLimit(2).help(
                row.detail)
            }
          }.padding(.leading, CGFloat(min(6, row.level) * 19))
        }
      }.padding(22)
    }
  }
}

struct Figure: View {
  let title, value: String
  var color: Color = .primary
  var body: some View {
    VStack(alignment: .leading, spacing: 4) {
      Text(LocalizedStringKey(title)).foregroundStyle(.secondary).font(.subheadline)
      Text(value).font(.title2.bold()).monospacedDigit().foregroundStyle(color)
    }.lineLimit(1).minimumScaleFactor(0.75)
      .frame(maxWidth: .infinity, alignment: .leading)
      .padding(11).background(.quaternary.opacity(0.45), in: .rect(cornerRadius: 10))
  }
}
