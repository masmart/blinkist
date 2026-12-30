import CryptoKit
import UIKit

/// Loads covers once and keeps them on disk, so they also show offline.
actor ImageStore {
    static let shared = ImageStore()

    private let memory = NSCache<NSURL, UIImage>()
    private var loading: [URL: Task<UIImage?, Never>] = [:]
    private let folder = URL.cachesDirectory.appending(path: "Covers", directoryHint: .isDirectory)

    func image(_ address: URL) async -> UIImage? {
        if let image = memory.object(forKey: address as NSURL) { return image }
        if let task = loading[address] { return await task.value }
        let name = SHA256.hash(data: Data(address.absoluteString.utf8)).map { String(format: "%02x", $0) }.joined()
        let file = folder.appending(path: name)
        let task = Task.detached { () -> UIImage? in
            var data = try? Data(contentsOf: file)
            if data == nil, let (fresh, response) = try? await URLSession.shared.data(from: address),
               (response as? HTTPURLResponse)?.statusCode == 200 {
                data = fresh
            }
            guard let data, let full = UIImage(data: data) else { return nil }
            try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
            if !FileManager.default.fileExists(atPath: file.path) { try? data.write(to: file, options: .atomic) }
            let largest: CGFloat = 900
            let scale = min(1, largest / max(full.size.width, full.size.height, 1))
            return await full.byPreparingThumbnail(ofSize: CGSize(width: full.size.width * scale, height: full.size.height * scale)) ?? full
        }
        loading[address] = task
        let image = await task.value
        loading[address] = nil
        if let image { memory.setObject(image, forKey: address as NSURL) }
        return image
    }

    /// The average colour of a picture.
    func average(_ address: URL) async -> UIColor? {
        guard let picture = await image(address)?.cgImage else { return nil }
        var pixel = [UInt8](repeating: 0, count: 4)
        let drawn = pixel.withUnsafeMutableBytes { bytes -> Bool in
            guard let context = CGContext(
                data: bytes.baseAddress, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4,
                space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
            ) else { return false }
            context.interpolationQuality = .medium
            context.draw(picture, in: CGRect(x: 0, y: 0, width: 1, height: 1))
            return true
        }
        guard drawn else { return nil }
        return UIColor(red: CGFloat(pixel[0]) / 255, green: CGFloat(pixel[1]) / 255, blue: CGFloat(pixel[2]) / 255, alpha: 1)
    }
}
