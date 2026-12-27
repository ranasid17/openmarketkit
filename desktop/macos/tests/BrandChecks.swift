import AppKit

@main
enum BrandChecks {
    static func main() throws {
        let url = URL(fileURLWithPath: CommandLine.arguments[1])
        let icon = NSBitmapImageRep(data: try Data(contentsOf: url))!
        // Sample inside the decoded 512 px icon, away from antialiased edges.
        func check(_ x: Int, _ y: Int, _ rgb: [Int]) {
            var pixel = [Int](repeating: 0, count: 4)
            icon.getPixel(&pixel, atX: x, y: y)
            precondition(pixel == rgb + [255], "Unexpected color at (\(x), \(y)): \(pixel)")
        }
        let navy = [0x13, 0x49, 0x72]
        let sky = [0x81, 0xae, 0xcf]
        // Inside the clockwise tile, outside an upright or counterclockwise tile.
        check(339, 106, [0xf4, 0x7b, 0x32])
        check(359, 149, [0xf4, 0x7b, 0x32])
        check(249, 148, sky)
        check(249, 198, navy)
        check(249, 240, navy)
        check(249, 297, sky)
        check(249, 360, sky)

        let menu = NSBitmapImageRep(
            bitmapDataPlanes: nil, pixelsWide: 100, pixelsHigh: 100, bitsPerSample: 8,
            samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
            bytesPerRow: 0, bitsPerPixel: 0
        )!
        let context = NSGraphicsContext(bitmapImageRep: menu)!.cgContext
        context.clear(CGRect(x: 0, y: 0, width: 100, height: 100))
        Brand.drawMark(context, template: true)
        precondition(menu.colorAt(x: 48, y: 63)!.alphaComponent == 0)
        precondition(menu.colorAt(x: 48, y: 45)!.alphaComponent == 1)
        precondition(menu.colorAt(x: 82, y: 16)!.alphaComponent == 1)
    }
}
