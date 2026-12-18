import AppKit
import SwiftUI

@MainActor
final class ApplicationDelegate: NSObject, NSApplicationDelegate {
  func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
  func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool
  {
    sender.activate(ignoringOtherApps: true)
    return true
  }
}

@main
struct AgentsWatch: App {
  @NSApplicationDelegateAdaptor(ApplicationDelegate.self) private var delegate
  @State private var monitor = Monitor()
  var body: some Scene {
    Window("Agents Watch", id: "overview") {
      Dashboard(monitor: monitor)
        .environment(\.locale, monitor.locale)
    }
    .defaultSize(width: 1000, height: 700)
    .defaultLaunchBehavior(.presented)
    .commands {
      CommandGroup(replacing: .appSettings) {
        Button(monitor.locale.ui("Settings…")) { monitor.showPreferences = true }.keyboardShortcut(
          ",")
      }
    }
    MenuBarExtra {
      QuickLook(monitor: monitor)
        .environment(\.locale, monitor.locale)
    } label: {
      let count = monitor.report?.count ?? 0
      let status = (monitor.report?.waiting ?? 0) > 0 ? "◆" : (count > 0 ? "●" : "○")
      let number = monitor.error ? "!" : monitor.report == nil ? "…" : count.formatted()
      Text("\(status) \(number)").monospacedDigit().accessibilityLabel(
        monitor.locale.ui("Running %lld", count))
    }.menuBarExtraStyle(.window)
  }
}
