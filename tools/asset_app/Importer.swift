import UIKit
import Photos
import CryptoKit

/// This application requests add-only Photos access. It never searches or
/// deletes media, or opens a messaging app. The document is local to this app.
@main
final class Importer: UIResponder, UIApplicationDelegate {
    var window: UIWindow?
    private let label = UILabel()
    private let button = UIButton(type: .system)
    private let fm = FileManager.default
    private let names = ["wx-lab.jpg", "wx-lab.mp4", "wx-lab.txt"]
    private let stickers = ProcessInfo.processInfo.arguments.contains("--prepare-stickers")

    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        let root = UIViewController()
        let title = UILabel()
        title.text = "WX Lab Assets"
        title.font = .preferredFont(forTextStyle: .title1)
        label.numberOfLines = 0
        label.font = .preferredFont(forTextStyle: .body)
        label.accessibilityIdentifier = "wx.assets.status"
        label.text = "添加一张测试图和一段 3 秒视频到照片，并在本机文件中保存 wx-lab.txt。只写入合成素材。"
        button.setTitle("准备三项测试素材", for: .normal)
        if stickers {
            label.text = "仅添加 WX-S 静态贴纸和 WX-G 动图到照片。"
            button.setTitle("准备两项表情素材", for: .normal)
        }
        button.addTarget(self, action: #selector(start), for: .touchUpInside)
        button.accessibilityIdentifier = "wx.assets.prepare"
        let stack = UIStackView(arrangedSubviews: [title, label, button])
        stack.translatesAutoresizingMaskIntoConstraints = false
        stack.axis = .vertical
        stack.spacing = 24
        root.view.backgroundColor = .systemBackground
        root.view.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: root.view.safeAreaLayoutGuide.leadingAnchor, constant: 26),
            stack.trailingAnchor.constraint(equalTo: root.view.safeAreaLayoutGuide.trailingAnchor, constant: -26),
            stack.centerYAnchor.constraint(equalTo: root.view.centerYAnchor)
        ])
        let win = UIWindow(frame: UIScreen.main.bounds)
        win.rootViewController = root
        win.makeKeyAndVisible()
        window = win
        if stickers || ProcessInfo.processInfo.arguments.contains("--prepare-lab-assets") {
            DispatchQueue.main.async { self.start() }
        }
        return true
    }

    private func digest(_ url: URL) throws -> String {
        SHA256.hash(data: try Data(contentsOf: url)).map { String(format: "%02x", $0) }.joined()
    }

    @objc private func start() {
        guard button.isEnabled else { return }
        button.isEnabled = false
        do {
            try prepare()
        } catch {
            label.text = "已停止。请检查素材、签名或文件状态，勿重复导入。"
        }
    }

    private func prepare() throws {
        guard let base = Bundle.main.resourceURL?.appendingPathComponent("fixtures"),
              let support = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first,
              let documents = fm.urls(for: .documentDirectory, in: .userDomainMask).first else {
            label.text = "缺少应用目录。"
            return
        }
        let directory = stickers ? base.appendingPathComponent("stickers") : base
        let selected = stickers ? ["WX-S.png", "WX-G.gif"] : names
        let manifestData = try Data(contentsOf: directory.appendingPathComponent("manifest.json"))
        let hashes = try JSONDecoder().decode([String:String].self, from: manifestData)
        let items = selected.map { directory.appendingPathComponent($0) }
        guard hashes.count == selected.count else { label.text = "清单不符。"; return }
        for item in items {
            guard try digest(item) == hashes[item.lastPathComponent] else {
                label.text = "测试素材校验失败。"
                return
            }
        }
        try fm.createDirectory(at: support, withIntermediateDirectories: true)
        let file = documents.appendingPathComponent(names[2])
        let receipt = support.appendingPathComponent(stickers ? "wx-lab-stickers.json" : "wx-lab-prepared.json")
        let marker = support.appendingPathComponent(stickers ? "wx-lab-stickers-pending" : "wx-lab-pending")
        let ready = stickers ? "已添加 WX-S 和 WX-G。请在微信中添加为表情。" : "已准备测试图、3 秒视频和本机文件。请回到微信「我」。"
        if fm.fileExists(atPath: receipt.path) {
            let previous = try JSONDecoder().decode([String:String].self, from: Data(contentsOf: receipt))
            guard previous == hashes, try stickers || digest(file) == hashes[names[2]] else {
                label.text = "已有记录与本次素材不符，未重新导入。"
                return
            }
            label.text = "已有成功记录，未重复导入。请核对照片仍可见。"
            return
        }
        guard !fm.fileExists(atPath: marker.path) else {
            label.text = "上一次写入的结果不明确。请核对照片，未重复导入。"
            return
        }
        if !stickers, fm.fileExists(atPath: file.path), try digest(file) != hashes[names[2]] {
            label.text = "已有同名文件，停止以免覆盖。"
            return
        }

        PHPhotoLibrary.requestAuthorization(for: .addOnly) { access in
            DispatchQueue.main.async {
                guard access == .authorized else {
                    self.label.text = "需要允许仅添加照片。尚未导入素材。"
                    self.button.isEnabled = true
                    return
                }
                do {
                    if !self.stickers && !self.fm.fileExists(atPath: file.path) {
                        try self.fm.copyItem(at: items[2], to: file)
                    }
                    guard try self.stickers || self.digest(file) == hashes[self.names[2]] else {
                        self.label.text = "本机文件校验失败。"
                        return
                    }
                    try manifestData.write(to: marker, options: .withoutOverwriting)
                } catch {
                    self.label.text = "文件写入失败，未添加照片。"
                    return
                }
                self.label.text = "正在导入，请保持本页打开。"
                PHPhotoLibrary.shared().performChanges({
                    let second: PHAssetResourceType = self.stickers ? .photo : .video
                    for (url, kind) in [(items[0], PHAssetResourceType.photo), (items[1], second)] {
                        let options = PHAssetResourceCreationOptions()
                        options.originalFilename = url.lastPathComponent
                        let asset = PHAssetCreationRequest.forAsset()
                        asset.addResource(with: kind, fileURL: url, options: options)
                    }
                }, completionHandler: { success, _ in
                    DispatchQueue.main.async {
                        guard success else {
                            self.label.text = "照片导入失败，未写入成功记录。请核对相册。"
                            return
                        }
                        do {
                            try manifestData.write(to: receipt, options: .atomic)
                            self.label.text = ready
                        } catch {
                            self.label.text = "照片已写入，回执写入失败。请勿重复导入。"
                        }
                    }
                })
            }
        }
    }
}
