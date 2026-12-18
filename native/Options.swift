import Foundation

struct Options: Codable {
  var claude = true
  var codex = true
  var cursor = true
  var factory = "auto"
  var seconds = 5
  var limits = true
  var tokens = true
  var history = true
  var notify = false
  var titles = true

  var arguments: [String] {
    var result: [String] = []
    if !claude { result.append("claude") }
    if !codex { result.append("codex") }
    if !cursor { result.append("cursor") }
    if factory != "auto" { result.append("factory-" + factory) }
    return result
  }
}
