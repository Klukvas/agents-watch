import SwiftUI

struct ChatTitle: View {
  let title: String
  let url: String

  var body: some View {
    if let target = URL(string: url), ["codex", "claude"].contains(target.scheme ?? "") {
      Link(destination: target) {
        HStack(spacing: 5) {
          Text(title).lineLimit(2).multilineTextAlignment(.leading).font(.headline)
          Image(systemName: "arrow.up.right").font(.caption).foregroundStyle(.secondary)
        }
      }.buttonStyle(.plain)
        .help(target.scheme == "codex" ? "Открыть чат в Codex" : "Открыть окно Claude")
    } else {
      Text(title).font(.headline).lineLimit(2)
    }
  }
}
