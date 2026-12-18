import SwiftUI
import UserNotifications

struct Preferences: View {
  @Bindable var monitor: Monitor
  @Environment(\.dismiss) private var dismiss
  @State private var denied = false
  var body: some View {
    VStack(spacing: 0) {
      HStack {
        Text("Settings").font(.title2.bold())
        Spacer()
        Button("Done") { dismiss() }.keyboardShortcut(.defaultAction)
      }.padding(.horizontal, 22).padding(.top, 18)
      Form {
        Section {
          Picker("Language", selection: $monitor.language) {
            Text("System").tag(AppLanguage.system)
            Text(verbatim: "English").tag(AppLanguage.en)
            Text(verbatim: "Русский").tag(AppLanguage.ru)
          }.pickerStyle(.segmented)
        }
        Section("Sources") {
          source("Claude Code", "claude", $monitor.options.claude)
          source("Codex · Desktop + exec", "codex", $monitor.options.codex)
          source("Cursor · Agent CLI", "cursor", $monitor.options.cursor)
          Picker("Factory", selection: $monitor.options.factory) {
            Text("Auto").tag("auto")
            Text("Show").tag("on")
            Text("Hide").tag("off")
          }.pickerStyle(.segmented)
          Text(
            "Auto shows factory views when it detects the scripts or log. Agent settings stay unchanged."
          )
          .font(.footnote).foregroundStyle(.secondary)
        }
        Section("Display and refresh") {
          Picker("Refresh every", selection: $monitor.options.seconds) {
            ForEach([3, 5, 10, 30], id: \.self) { Text("\($0) s").tag($0) }
          }
          Toggle("Show task titles in the menu", isOn: $monitor.options.titles)
          Toggle("Show limits when available", isOn: $monitor.options.limits)
          Toggle("Token usage", isOn: $monitor.options.tokens)
          Toggle("Show history", isOn: $monitor.options.history)
          Toggle("Notify me about failures and requests", isOn: $monitor.options.notify)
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
            Text("Allow notifications for Agents Watch in System Settings.").foregroundStyle(
              .orange)
          }
        }
        Section("Local data") {
          Text(
            "The monitor reads processes and local session files. It keeps 30 days of summaries on this Mac. Hiding a section keeps its history. Input requests and limits require the corresponding hooks."
          )
          .font(.footnote).foregroundStyle(.secondary)
        }
      }.formStyle(.grouped)
    }.frame(width: 524, height: 660)
  }

  private func source(_ label: String, _ key: String, _ value: Binding<Bool>) -> some View {
    Toggle(isOn: value) {
      HStack {
        Text(label)
        Spacer()
        Text(monitor.report?.available.contains(key) == true ? "Detected" : "No data")
          .font(.subheadline).foregroundStyle(.secondary)
      }
    }.accessibilityLabel(label)
  }
}
