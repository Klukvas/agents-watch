import Foundation

@main
struct LanguageTests {
  static func main() {
    let name = "language-tests-" + UUID().uuidString
    let preferences = UserDefaults(suiteName: name)!
    defer { preferences.removePersistentDomain(forName: name) }
    preferences.set("existing settings", forKey: "display")
    precondition(AppLanguage(defaults: preferences) == .system)
    precondition(AppLanguage.system.resolve(["ru-UA", "en-US"]) == "ru")
    precondition(AppLanguage.system.resolve(["en-GB", "ru"]) == "en")
    precondition(AppLanguage.system.resolve(["uk-UA", "ru"]) == "en")
    precondition(AppLanguage.system.resolve([]) == "en")
    for choice in AppLanguage.allCases {
      preferences.set(choice.rawValue, forKey: AppLanguage.preferenceKey)
      precondition(AppLanguage(defaults: preferences) == choice)
    }
    precondition(AppLanguage.ru.resolve(["en"]) == "ru")
    precondition(AppLanguage.en.resolve(["ru"]) == "en")
    preferences.set("unknown", forKey: AppLanguage.preferenceKey)
    precondition(AppLanguage(defaults: preferences) == .system)
    precondition(preferences.string(forKey: "display") == "existing settings")
    print("Language selection and fallback passed.")
  }
}
