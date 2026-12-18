import AppKit

func color(_ hex: Int, _ alpha: Double = 1) -> NSColor {
  NSColor(
    srgbRed: CGFloat((hex >> 16) & 255) / 255, green: CGFloat((hex >> 8) & 255) / 255,
    blue: CGFloat(hex & 255) / 255, alpha: alpha)
}

func bitmap(_ w: Int, _ h: Int, _ scale: CGFloat = 1, _ path: String, _ draw: () -> Void) {
  let bitmap = NSBitmapImageRep(
    bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h, bitsPerSample: 8, samplesPerPixel: 4,
    hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
  let ctx = NSGraphicsContext(bitmapImageRep: bitmap)!
  NSGraphicsContext.saveGraphicsState()
  NSGraphicsContext.current = ctx
  ctx.cgContext.scaleBy(x: scale, y: scale)
  draw()
  NSGraphicsContext.restoreGraphicsState()
  try! bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path))
}
func drawIcon() {
  let tile = NSBezierPath(
    roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 185, yRadius: 185)
  NSGraphicsContext.saveGraphicsState()
  let shadow = NSShadow()
  shadow.shadowBlurRadius = 24
  shadow.shadowOffset = NSSize(width: 0, height: -12)
  shadow.shadowColor = color(0x001222, 0.28)
  shadow.set()
  color(0x071423).setFill()
  tile.fill()
  NSGraphicsContext.restoreGraphicsState()
  tile.addClip()
  NSGradient(colors: [color(0x16405a), color(0x0b263e), color(0x071626)])!.draw(
    in: tile, angle: -75)
  for i in [138, 216, 294] {
    let arc = NSBezierPath(ovalIn: NSRect(x: 512 - i, y: 512 - i, width: i * 2, height: i * 2))
    color(0x9befff, i == 294 ? 0.22 : 0.13).setStroke()
    arc.lineWidth = i == 294 ? 11 : 5
    arc.stroke()
  }
  let arc = NSBezierPath()
  arc.appendArc(withCenter: NSPoint(x: 512, y: 512), radius: 294, startAngle: 35, endAngle: 146)
  color(0x44f0cf).setStroke()
  arc.lineWidth = 28
  arc.lineCapStyle = .round
  arc.stroke()
  let arc2 = NSBezierPath()
  arc2.appendArc(withCenter: NSPoint(x: 512, y: 512), radius: 294, startAngle: 215, endAngle: 326)
  color(0x44c2ff).setStroke()
  arc2.lineWidth = 28
  arc2.lineCapStyle = .round
  arc2.stroke()
  let path = NSBezierPath()
  path.move(to: NSPoint(x: 212, y: 509))
  for (x, y) in [(365, 509), (449, 665), (562, 359), (649, 509), (812, 509)] {
    path.line(to: NSPoint(x: x, y: y))
  }
  let glow = NSShadow()
  glow.shadowBlurRadius = 22
  glow.shadowOffset = .zero
  glow.shadowColor = color(0x56e5ff, 0.7)
  glow.set()
  path.lineWidth = 57
  path.lineJoinStyle = .round
  path.lineCapStyle = .round
  color(0xf1fffd).setStroke()
  path.stroke()
  for x in [212, 812] {
    color(0x61f5df).setFill()
    NSBezierPath(ovalIn: NSRect(x: x - 44, y: 465, width: 88, height: 88)).fill()
  }
}
for size in [16, 32, 128, 256, 512] {
  for s in [1, 2] {
    let side = size * s
    bitmap(
      side, side, CGFloat(side) / 1024,
      "Watch.iconset/icon_\(size)x\(size)\(s==2 ? "@2x" : "").png", drawIcon)
  }
}
