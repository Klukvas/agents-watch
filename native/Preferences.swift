import SwiftUI
import UserNotifications

struct Preferences: View {
  @Bindable var monitor: Monitor
  @Environment(\.dismiss) private var dismiss
  @State private var denied = false
  var body: some View {
    VStack(spacing: 0) {
      HStack {
        Text("Настройки").font(.title2.bold())
        Spacer()
        Button("Готово") { dismiss() }.keyboardShortcut(.defaultAction)
      }.padding(.horizontal, 22).padding(.top, 18)
      Form {
        Section("Источники") {
          source("Claude Code", "claude", $monitor.options.claude)
          source("Codex · Desktop и exec", "codex", $monitor.options.codex)
          source("Cursor · Agent CLI", "cursor", $monitor.options.cursor)
          Picker("Фабрика", selection: $monitor.options.factory) {
            Text("Авто").tag("auto")
            Text("Показывать").tag("on")
            Text("Скрыть").tag("off")
          }.pickerStyle(.segmented)
          Text(
            "В режиме «Авто» разделы фабрики видны при наличии её скриптов или журнала. Настройки агентов не меняются."
          )
          .font(.footnote).foregroundStyle(.secondary)
        }
        Section("Вид и обновление") {
          Picker("Обновлять каждые", selection: $monitor.options.seconds) {
            ForEach([3, 5, 10, 30], id: \.self) { Text("\($0) с").tag($0) }
          }
          Toggle("Названия задач в меню", isOn: $monitor.options.titles)
          Toggle("Лимиты при наличии данных", isOn: $monitor.options.limits)
          Toggle("Расход токенов", isOn: $monitor.options.tokens)
          Toggle("Раздел «История»", isOn: $monitor.options.history)
          Toggle("Уведомления об ошибках и запросах", isOn: $monitor.options.notify)
            .onChange(of: monitor.options.notify) {
              if monitor.options.notify {
                Task {
                  let granted = try? await UNUserNotificationCenter.current().requestAuthorization(
                    options: [.alert])
                  denied = granted != true
                  if denied { monitor.options.notify = false }
                }
              }
            }
          if denied {
            Text("Разреши уведомления для Agents Watch в настройках macOS.").foregroundStyle(
              .orange)
          }
        }
        Section("Локальные данные") {
          Text(
            "Монитор читает процессы и локальные файлы сессий. Сводки за 30 дней остаются на этом Mac. Скрытие разделов не удаляет историю. Для запросов и лимитов Claude Code нужны подключённые хуки."
          )
          .font(.footnote).foregroundStyle(.secondary)
        }
      }.formStyle(.grouped)
    }.frame(width: 490, height: 610)
  }

  private func source(_ label: String, _ key: String, _ value: Binding<Bool>) -> some View {
    Toggle(isOn: value) {
      HStack {
        Text(label)
        Spacer()
        Text(monitor.report?.available.contains(key) == true ? "Обнаружен" : "Нет данных")
          .font(.subheadline).foregroundStyle(.secondary)
      }
    }.accessibilityLabel(label)
  }
}
