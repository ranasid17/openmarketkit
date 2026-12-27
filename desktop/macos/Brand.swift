import AppKit

enum Brand {
    static let name = "OpenMarketKit"
    static let ink = NSColor(srgbRed: 0x13 / 255, green: 0x49 / 255, blue: 0x72 / 255, alpha: 1)
    private static let sky = NSColor(srgbRed: 0x81 / 255, green: 0xae / 255, blue: 0xcf / 255, alpha: 1)
    private static let orange = NSColor(srgbRed: 0xf4 / 255, green: 0x7b / 255, blue: 0x32 / 255, alpha: 1)

    static func drawMark(_ context: CGContext, template: Bool) {
        context.saveGState()
        defer { context.restoreGState() }
        // Match the 100-unit, top-left coordinate system in docs/brand.
        context.translateBy(x: 0, y: 100)
        context.scaleBy(x: 1, y: -1)
        let foreground = template ? NSColor.black : ink

        func square(_ x: CGFloat, _ y: CGFloat, _ color: NSColor) {
            context.setFillColor(color.cgColor)
            context.fill(CGRect(x: x, y: y, width: 26, height: 26))
        }

        func wedge(_ y: CGFloat, _ color: NSColor) {
            context.setFillColor(color.cgColor)
            context.move(to: CGPoint(x: 35, y: y))
            context.addLine(to: CGPoint(x: 61, y: y))
            context.addLine(to: CGPoint(x: 61, y: y + 5))
            context.addLine(to: CGPoint(x: 48, y: y + 18))
            context.addLine(to: CGPoint(x: 35, y: y + 5))
            context.fillPath()
        }

        square(5, 10, foreground)
        square(5, 40, foreground)
        square(5, 70, foreground)
        square(65, 40, foreground)
        square(65, 70, foreground)
        square(35, 10, foreground)
        // Leave the lower half of the center cell open in the menu silhouette.
        if !template {
            wedge(10, sky)
            square(35, 40, sky)
        }
        wedge(40, foreground)
        square(35, 70, template ? foreground : sky)

        context.translateBy(x: 82.5, y: 16.5)
        context.rotate(by: 19 * .pi / 180)
        context.setFillColor((template ? foreground : orange).cgColor)
        context.fill(CGRect(x: -12.5, y: -12.5, width: 25, height: 25))
    }
}
