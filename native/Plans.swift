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
        Text("Задачи").font(.title2.bold())
        Spacer()
        Text("Активны \(open.count(where: \.isLive))  ·  На паузе \(open.count { !$0.isLive })")
          .foregroundStyle(.secondary).monospacedDigit()
      }
      TextField("Найти задачу или шаг", text: $query).textFieldStyle(.roundedBorder)
      if plans.isEmpty {
        ContentUnavailableView(
          query.isEmpty ? "Пока нет планов" : "Задачи не найдены",
          systemImage: "checklist",
          description: Text(
            query.isEmpty
              ? "Здесь появятся этапы сессий, опубликовавших план, и активных исполнителей."
              : "Попробуй другое название."))
      } else {
        ScrollView {
          LazyVStack(alignment: .leading, spacing: 12) {
            ForEach(open) { plan in PlanCard(plan: plan) }
            if !closed.isEmpty {
              DisclosureGroup("С итогом · \(closed.count)", isExpanded: $showClosed) {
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
