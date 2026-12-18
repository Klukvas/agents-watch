import SwiftUI

struct Plans: View {
  let report: Report
  @State private var query = ""
  @State private var showClosed = false

  var body: some View {
    let plans = report.plans.filter { plan in
      query.isEmpty || plan.title.localizedCaseInsensitiveContains(query)
        || plan.steps.contains { $0.title.localizedCaseInsensitiveContains(query) }
    }
    let open = plans.filter { !$0.closed }
    let closed = plans.filter(\.closed)
    VStack(alignment: .leading, spacing: 14) {
      HStack {
        Text("Tasks").font(.title2.bold())
        Spacer()
        Text("Active \(open.count(where: \.isLive))  ·  Paused \(open.count { !$0.isLive })")
          .foregroundStyle(.secondary).monospacedDigit()
      }
      TextField("Find a task or step", text: $query).textFieldStyle(.roundedBorder)
      if plans.isEmpty {
        ContentUnavailableView(
          query.isEmpty ? "No plans yet" : "No matching tasks",
          systemImage: "checklist",
          description: Text(
            query.isEmpty
              ? "Stages appear when a session publishes a plan or a worker starts."
              : "Try another name."))
      } else {
        ScrollView {
          LazyVStack(alignment: .leading, spacing: 12) {
            ForEach(open) { plan in PlanCard(plan: plan) }
            if !closed.isEmpty {
              DisclosureGroup("Closed · \(closed.count)", isExpanded: $showClosed) {
                ForEach(closed) { plan in PlanCard(plan: plan) }
              }.padding(.vertical, 8)
            }
          }.padding(.trailing, 6)
        }
      }
    }.padding(20)
      .onChange(of: query) { showClosed = !query.isEmpty }
  }
}
