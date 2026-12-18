import Foundation

enum AppLanguage: String, CaseIterable {
  case system, en, ru

  static let preferenceKey = "interfaceLanguage"

  init(defaults: UserDefaults) {
    self = Self(rawValue: defaults.string(forKey: Self.preferenceKey) ?? "") ?? .system
  }

  func resolve(_ preferred: [String] = Locale.preferredLanguages) -> String {
    guard self == .system else { return rawValue }
    let primary = Locale(identifier: preferred.first ?? "en")
    return primary.language.languageCode?.identifier == "ru" ? "ru" : "en"
  }
}

extension Locale {
  func ui(_ key: String, _ arguments: CVarArg...) -> String {
    let code = language.languageCode?.identifier ?? "en"
    let table = Bundle.main.path(forResource: code, ofType: "lproj").flatMap(Bundle.init(path:))
    let format = table?.localizedString(forKey: key, value: nil, table: nil) ?? key
    return arguments.isEmpty ? format : String(format: format, locale: self, arguments: arguments)
  }
}
