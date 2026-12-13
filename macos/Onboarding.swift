import AppKit
import Foundation
import Speech

/// Guided onboarding in blocks: welcome → local or cloud → GitHub → Dropbox → permissions → prepare → ready,
/// plus recovery of an existing space. Visual layer: soft colour bubbles behind a glass card, one idea per
/// screen, large friendly type, selectable option cards, accent primary buttons, progress dots, slide fades.
/// The person never touches settings or a terminal. Product gates stay in force under every profile.
enum PermissionProfile: String {
    case askFirst = "ask_first"
    case fullControl = "full_control"
    case neverAsk = "never_ask"
}

struct OnboardingState {
    var spaceName = "Mi Second Brain"
    var parentFolder = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Documents")
    var cloud = false
    var gitRepository = ""
    var dropboxFolder: URL?
    var profile = PermissionProfile.neverAsk
    var clients = "both"
    /// Clients chosen on the environment screen ("claude", "codex", "antigravity").
    var chosenClients: Set<String> = []
    /// Mac permissions the person confirmed or the installer detected ("accessibility", "screen", "disk", "chrome").
    var macGranted: Set<String> = []
    var instance: URL?
    var recoverFromGit = false
    /// Screen 2 choice: nil (not chosen yet), "create" or "existing".
    var spaceChoice: String?
    /// True once `git ls-remote` on `gitRepository` succeeded from this Mac.
    var gitVerified = false
    /// GitHub account connected from the installer (login) and its token, kept only in memory; the keychain holds it for git.
    var gitLogin = ""
    var gitToken = ""
    /// Dropbox folder for this space's originals exists.
    var dropboxReady = false
    /// 4.3.1 vault chosen on screen 2 («En la versión anterior»): its memory is migrated into the new space.
    var legacyRoot: URL?
    /// Counts reported by `migrate`, shown on the final screen.
    var migrationSummary = ""
    /// True once `migrate` finished for this space in this run; a retry after a failure repeats it.
    var migrationDone = false
}

// MARK: - Runtime

final class Runtime {
    static var support: URL {
        if let configured = ProcessInfo.processInfo.environment["SB_INSTALL_SUPPORT"] { return URL(fileURLWithPath: configured) }
        return FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Second Brain/runtimes")
    }
    static func run(_ args: [String], input: Data? = nil, done: @escaping (Bool, String) -> Void) {
        let resources = Bundle.main.resourceURL!
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                let executable = try RuntimeInstall.install(resources: resources, support: support)
                let task = Process(); let output = Pipe(); let errors = Pipe(); let stdin = Pipe()
                task.executableURL = executable; task.arguments = args
                task.standardOutput = output; task.standardError = errors; task.standardInput = stdin
                try task.run()
                let group = DispatchGroup()
                var data = Data(); var error = Data()
                group.enter(); DispatchQueue.global().async { data = output.fileHandleForReading.readDataToEndOfFile(); group.leave() }
                group.enter(); DispatchQueue.global().async { error = errors.fileHandleForReading.readDataToEndOfFile(); group.leave() }
                if let bytes = input { try? stdin.fileHandleForWriting.write(contentsOf: bytes) }
                try? stdin.fileHandleForWriting.close()
                group.wait()
                task.waitUntilExit()
                let text = String(data: task.terminationStatus == 0 ? data : error, encoding: .utf8) ?? "No se pudo leer la respuesta."
                DispatchQueue.main.async { done(task.terminationStatus == 0, text) }
            } catch {
                DispatchQueue.main.async { done(false, error.localizedDescription) }
            }
        }
    }
    static func json(_ text: String) -> [String: Any]? {
        text.data(using: .utf8).flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
    }
    static func plain(_ text: String) -> String {
        if let value = json(text), let message = value["error"] as? String { return message }
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

// MARK: - Design system

enum Design {
    static let accent = NSColor(srgbRed: 0.19, green: 0.42, blue: 0.98, alpha: 1)
    static let bubbleA = NSColor(srgbRed: 0.55, green: 0.70, blue: 1.00, alpha: 0.85)
    static let bubbleB = NSColor(srgbRed: 1.00, green: 0.72, blue: 0.60, alpha: 0.80)
    static let bubbleC = NSColor(srgbRed: 0.72, green: 0.62, blue: 1.00, alpha: 0.80)
    static let bubbleD = NSColor(srgbRed: 0.62, green: 0.93, blue: 0.84, alpha: 0.80)
    static let cardWidth: CGFloat = 680
    static let inset: CGFloat = 52
    static let contentWidth: CGFloat = cardWidth - 2 * inset

    static func title(_ text: String) -> NSTextField {
        let label = NSTextField(wrappingLabelWithString: text)
        label.font = .systemFont(ofSize: 30, weight: .bold)
        label.preferredMaxLayoutWidth = contentWidth
        return label
    }
    static func body(_ text: String, size: CGFloat = 15, secondary: Bool = false) -> NSTextField {
        let label = NSTextField(wrappingLabelWithString: text)
        label.font = .systemFont(ofSize: size, weight: .regular)
        label.textColor = secondary ? .secondaryLabelColor : .labelColor
        label.preferredMaxLayoutWidth = contentWidth
        return label
    }
    static func caption(_ text: String) -> NSTextField {
        let label = NSTextField(wrappingLabelWithString: text)
        label.font = .systemFont(ofSize: 12.5)
        label.textColor = .secondaryLabelColor
        label.preferredMaxLayoutWidth = contentWidth
        return label
    }
    static func heading(_ text: String) -> NSTextField {
        let label = NSTextField(labelWithString: text)
        label.font = .systemFont(ofSize: 13, weight: .semibold)
        label.textColor = .secondaryLabelColor
        return label
    }
    static func symbol(_ name: String, size: CGFloat, color: NSColor = accent) -> NSImageView {
        let view = NSImageView()
        if let image = NSImage(systemSymbolName: name, accessibilityDescription: nil) {
            view.image = image.withSymbolConfiguration(.init(pointSize: size, weight: .medium))
        }
        view.contentTintColor = color
        view.setContentHuggingPriority(.required, for: .horizontal)
        return view
    }
    /// Official marks of the clients (vector data from Simple Icons, CC0; the trademarks belong to Anthropic and OpenAI),
    /// drawn as templates so they take the accent colour.
    static let logoSVG: [String: String] = [
        "claude": #"<svg role="img" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><title>Claude</title><path d="m4.7144 15.9555 4.7174-2.6471.079-.2307-.079-.1275h-.2307l-.7893-.0486-2.6956-.0729-2.3375-.0971-2.2646-.1214-.5707-.1215-.5343-.7042.0546-.3522.4797-.3218.686.0608 1.5179.1032 2.2767.1578 1.6514.0972 2.4468.255h.3886l.0546-.1579-.1336-.0971-.1032-.0972L6.973 9.8356l-2.55-1.6879-1.3356-.9714-.7225-.4918-.3643-.4614-.1578-1.0078.6557-.7225.8803.0607.2246.0607.8925.686 1.9064 1.4754 2.4893 1.8336.3643.3035.1457-.1032.0182-.0728-.164-.2733-1.3539-2.4467-1.445-2.4893-.6435-1.032-.17-.6194c-.0607-.255-.1032-.4674-.1032-.7285L6.287.1335 6.6997 0l.9957.1336.419.3642.6192 1.4147 1.0018 2.2282 1.5543 3.0296.4553.8985.2429.8318.091.255h.1579v-.1457l.1275-1.706.2368-2.0947.2307-2.6957.0789-.7589.3764-.9107.7468-.4918.5828.2793.4797.686-.0668.4433-.2853 1.8517-.5586 2.9021-.3643 1.9429h.2125l.2429-.2429.9835-1.3053 1.6514-2.0643.7286-.8196.85-.9046.5464-.4311h1.0321l.759 1.1293-.34 1.1657-1.0625 1.3478-.8804 1.1414-1.2628 1.7-.7893 1.36.0729.1093.1882-.0183 2.8535-.607 1.5421-.2794 1.8396-.3157.8318.3886.091.3946-.3278.8075-1.967.4857-2.3072.4614-3.4364.8136-.0425.0304.0486.0607 1.5482.1457.6618.0364h1.621l3.0175.2247.7892.522.4736.6376-.079.4857-1.2142.6193-1.6393-.3886-3.825-.9107-1.3113-.3279h-.1822v.1093l1.0929 1.0686 2.0035 1.8092 2.5075 2.3314.1275.5768-.3218.4554-.34-.0486-2.2039-1.6575-.85-.7468-1.9246-1.621h-.1275v.17l.4432.6496 2.3436 3.5214.1214 1.0807-.17.3521-.6071.2125-.6679-.1214-1.3721-1.9246L14.38 17.959l-1.1414-1.9428-.1397.079-.674 7.2552-.3156.3703-.7286.2793-.6071-.4614-.3218-.7468.3218-1.4753.3886-1.9246.3157-1.53.2853-1.9004.17-.6314-.0121-.0425-.1397.0182-1.4328 1.9672-2.1796 2.9446-1.7243 1.8456-.4128.164-.7164-.3704.0667-.6618.4008-.5889 2.386-3.0357 1.4389-1.882.929-1.0868-.0062-.1579h-.0546l-6.3385 4.1164-1.1293.1457-.4857-.4554.0608-.7467.2307-.2429 1.9064-1.3114Z"/></svg>"#,
        "github": #"<svg role="img" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><title>GitHub</title><path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/></svg>"#,
        "dropbox": #"<svg role="img" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><title>Dropbox</title><path d="M6 1.807L0 5.629l6 3.822 6.001-3.822L6 1.807zM18 1.807l-6 3.822 6 3.822 6-3.822-6-3.822zM0 13.274l6 3.822 6.001-3.822L6 9.452l-6 3.822zM18 9.452l-6 3.822 6 3.822 6-3.822-6-3.822zM6 18.371l6.001 3.822 6-3.822-6-3.822L6 18.371z"/></svg>"#,
        "codex": #"<svg role="img" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><title>OpenAI</title><path d="M22.2819 9.8211a5.9847 5.9847 0 0 0-.5157-4.9108 6.0462 6.0462 0 0 0-6.5098-2.9A6.0651 6.0651 0 0 0 4.9807 4.1818a5.9847 5.9847 0 0 0-3.9977 2.9 6.0462 6.0462 0 0 0 .7427 7.0966 5.98 5.98 0 0 0 .511 4.9107 6.051 6.051 0 0 0 6.5146 2.9001A5.9847 5.9847 0 0 0 13.2599 24a6.0557 6.0557 0 0 0 5.7718-4.2058 5.9894 5.9894 0 0 0 3.9977-2.9001 6.0557 6.0557 0 0 0-.7475-7.0729zm-9.022 12.6081a4.4755 4.4755 0 0 1-2.8764-1.0408l.1419-.0804 4.7783-2.7582a.7948.7948 0 0 0 .3927-.6813v-6.7369l2.02 1.1686a.071.071 0 0 1 .038.052v5.5826a4.504 4.504 0 0 1-4.4945 4.4944zm-9.6607-4.1254a4.4708 4.4708 0 0 1-.5346-3.0137l.142.0852 4.783 2.7582a.7712.7712 0 0 0 .7806 0l5.8428-3.3685v2.3324a.0804.0804 0 0 1-.0332.0615L9.74 19.9502a4.4992 4.4992 0 0 1-6.1408-1.6464zM2.3408 7.8956a4.485 4.485 0 0 1 2.3655-1.9728V11.6a.7664.7664 0 0 0 .3879.6765l5.8144 3.3543-2.0201 1.1685a.0757.0757 0 0 1-.071 0l-4.8303-2.7865A4.504 4.504 0 0 1 2.3408 7.872zm16.5963 3.8558L13.1038 8.364 15.1192 7.2a.0757.0757 0 0 1 .071 0l4.8303 2.7913a4.4944 4.4944 0 0 1-.6765 8.1042v-5.6772a.79.79 0 0 0-.407-.667zm2.0107-3.0231l-.142-.0852-4.7735-2.7818a.7759.7759 0 0 0-.7854 0L9.409 9.2297V6.8974a.0662.0662 0 0 1 .0284-.0615l4.8303-2.7866a4.4992 4.4992 0 0 1 6.6802 4.66zM8.3065 12.863l-2.02-1.1638a.0804.0804 0 0 1-.038-.0567V6.0742a4.4992 4.4992 0 0 1 7.3757-3.4537l-.142.0805L8.704 5.459a.7948.7948 0 0 0-.3927.6813zm1.0976-2.3654l2.602-1.4998 2.6069 1.4998v2.9994l-2.5974 1.4997-2.6067-1.4997Z"/></svg>"#]
    static func logo(_ client: String, size: CGFloat, color: NSColor = accent) -> NSImageView {
        let view = NSImageView()
        if let data = logoSVG[client]?.data(using: .utf8), let image = NSImage(data: data) {
            image.size = NSSize(width: size, height: size); image.isTemplate = true
            view.image = image; view.contentTintColor = color
        }
        view.setContentHuggingPriority(.required, for: .horizontal)
        return view
    }
    /// A tinted circle with a symbol inside: the visual anchor of every screen.
    static func badge(_ name: String, tint: NSColor = accent, diameter: CGFloat = 64) -> NSView {
        let circle = NSView(); circle.wantsLayer = true
        circle.layer?.backgroundColor = tint.withAlphaComponent(0.16).cgColor
        circle.layer?.cornerRadius = diameter / 2
        circle.translatesAutoresizingMaskIntoConstraints = false
        circle.widthAnchor.constraint(equalToConstant: diameter).isActive = true
        circle.heightAnchor.constraint(equalToConstant: diameter).isActive = true
        let icon = symbol(name, size: diameter * 0.42, color: tint)
        icon.translatesAutoresizingMaskIntoConstraints = false
        circle.addSubview(icon)
        NSLayoutConstraint.activate([icon.centerXAnchor.constraint(equalTo: circle.centerXAnchor), icon.centerYAnchor.constraint(equalTo: circle.centerYAnchor)])
        return circle
    }
    static func field(_ value: String, placeholder: String, width: CGFloat = contentWidth) -> NSTextField {
        let field = NSTextField(string: value)
        field.placeholderString = placeholder
        field.font = .systemFont(ofSize: 14)
        field.bezelStyle = .roundedBezel
        field.controlSize = .large
        field.widthAnchor.constraint(equalToConstant: width).isActive = true
        return field
    }
    /// Translucent surface: Liquid Glass when the system offers it, a vibrant material otherwise.
    static func glass(cornerRadius: CGFloat) -> NSView {
        if #available(macOS 26.0, *) {
            let view = NSGlassEffectView()
            view.cornerRadius = cornerRadius
            view.translatesAutoresizingMaskIntoConstraints = false
            return view
        }
        let view = NSVisualEffectView()
        view.material = .popover; view.blendingMode = .withinWindow; view.state = .active
        view.wantsLayer = true; view.layer?.cornerRadius = cornerRadius; view.layer?.masksToBounds = true
        view.translatesAutoresizingMaskIntoConstraints = false
        return view
    }
    /// Places `content` inside the glass with real margins. NSGlassEffectView pins its contentView to its own
    /// edges and ignores outside constraints, so the margins live on an inner container the glass fills.
    static func place(_ content: NSView, in glass: NSView, insets: NSEdgeInsets) {
        let inner = NSView()
        inner.translatesAutoresizingMaskIntoConstraints = false
        content.translatesAutoresizingMaskIntoConstraints = false
        inner.addSubview(content)
        NSLayoutConstraint.activate([content.leadingAnchor.constraint(equalTo: inner.leadingAnchor, constant: insets.left),
                                     content.trailingAnchor.constraint(equalTo: inner.trailingAnchor, constant: -insets.right),
                                     content.topAnchor.constraint(equalTo: inner.topAnchor, constant: insets.top),
                                     content.bottomAnchor.constraint(equalTo: inner.bottomAnchor, constant: -insets.bottom)])
        if #available(macOS 26.0, *), let effect = glass as? NSGlassEffectView {
            effect.contentView = inner
        } else {
            glass.addSubview(inner)
        }
        let edges = [inner.leadingAnchor.constraint(equalTo: glass.leadingAnchor), inner.trailingAnchor.constraint(equalTo: glass.trailingAnchor),
                     inner.topAnchor.constraint(equalTo: glass.topAnchor), inner.bottomAnchor.constraint(equalTo: glass.bottomAnchor)]
        edges.forEach { $0.priority = NSLayoutConstraint.Priority(999) }
        NSLayoutConstraint.activate(edges)
    }
}

/// Soft colour bubbles that drift behind the glass card.
final class BubbleBackground: NSView {
    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.backgroundColor = NSColor(srgbRed: 0.96, green: 0.97, blue: 1.0, alpha: 1).cgColor
        let specs: [(NSColor, CGFloat, CGPoint)] = [(Design.bubbleA, 420, CGPoint(x: -80, y: 360)), (Design.bubbleB, 360, CGPoint(x: 540, y: 460)),
                                                    (Design.bubbleC, 300, CGPoint(x: 560, y: -90)), (Design.bubbleD, 260, CGPoint(x: 40, y: -60))]
        for (color, size, origin) in specs {
            // A radial gradient fading to clear reads as a soft, out-of-focus bubble on every renderer.
            let bubble = CAGradientLayer()
            bubble.type = .radial
            bubble.frame = CGRect(origin: origin, size: CGSize(width: size * 1.6, height: size * 1.6))
            bubble.colors = [color.cgColor, color.withAlphaComponent(0.55).cgColor, color.withAlphaComponent(0).cgColor]
            bubble.locations = [0, 0.45, 1]
            bubble.startPoint = CGPoint(x: 0.5, y: 0.5); bubble.endPoint = CGPoint(x: 1, y: 1)
            layer?.addSublayer(bubble)
            let drift = CABasicAnimation(keyPath: "position")
            drift.fromValue = NSValue(point: NSPoint(x: bubble.position.x, y: bubble.position.y))
            drift.toValue = NSValue(point: NSPoint(x: bubble.position.x + 30, y: bubble.position.y - 24))
            drift.duration = 9 + Double(size) / 90; drift.autoreverses = true; drift.repeatCount = .infinity
            drift.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            bubble.add(drift, forKey: "drift")
        }
    }
    required init?(coder: NSCoder) { nil }
}

/// Accent filled primary button and quiet secondary button, drawn the same in and out of focus.
final class PillButton: NSButton {
    private var handler: () -> Void = {}
    private var primary = false
    convenience init(_ title: String, symbol: String? = nil, primary: Bool = false, action: @escaping () -> Void) {
        self.init(title: title, target: nil, action: nil)
        self.primary = primary; handler = action
        target = self; self.action = #selector(fire)
        isBordered = false; wantsLayer = true
        layer?.cornerRadius = 11
        layer?.backgroundColor = primary ? Design.accent.cgColor : Design.accent.withAlphaComponent(0.12).cgColor
        contentTintColor = primary ? .white : Design.accent
        font = .systemFont(ofSize: 14, weight: .semibold)
        if let symbol = symbol, let image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil) {
            self.image = image.withSymbolConfiguration(.init(pointSize: 13, weight: .semibold)); imagePosition = .imageLeading; imageHugsTitle = true
        }
        let text = NSMutableAttributedString(string: title)
        text.addAttributes([.foregroundColor: primary ? NSColor.white : Design.accent, .font: font!], range: NSRange(location: 0, length: text.length))
        attributedTitle = text
        heightAnchor.constraint(equalToConstant: 40).isActive = true
        if primary { keyEquivalent = "\r" }
    }
    override var intrinsicContentSize: NSSize { NSSize(width: super.intrinsicContentSize.width + (image == nil ? 30 : 38), height: 40) }
    override var isEnabled: Bool { didSet { alphaValue = isEnabled ? 1 : 0.4 } }
    @objc private func fire() { handler() }
    func retarget(_ action: @escaping () -> Void) { handler = action }
    /// Quiet text button for "Atrás" and other low-emphasis actions.
    func quiet() -> PillButton {
        layer?.backgroundColor = NSColor.clear.cgColor
        let text = NSMutableAttributedString(string: title)
        text.addAttributes([.foregroundColor: NSColor.secondaryLabelColor, .font: NSFont.systemFont(ofSize: 14, weight: .medium)], range: NSRange(location: 0, length: text.length))
        attributedTitle = text
        return self
    }
}

/// A selectable card with a symbol, a title and a one-line explanation. One group per screen.
final class OptionCards {
    private var cards: [NSView] = []
    private var marks: [NSImageView] = []
    private(set) var selected = 0
    var onSelect: ((Int) -> Void)?
    func add(to stack: NSStackView, symbol: String, title: String, detail: String, selected: Bool) {
        let index = cards.count
        let card = ClickableView { [weak self] in self?.select(index) }
        card.wantsLayer = true; card.layer?.cornerRadius = 16
        card.translatesAutoresizingMaskIntoConstraints = false
        card.widthAnchor.constraint(equalToConstant: Design.contentWidth).isActive = true
        let icon = Design.symbol(symbol, size: 22)
        icon.widthAnchor.constraint(equalToConstant: 34).isActive = true
        let titleLabel = NSTextField(labelWithString: title); titleLabel.font = .systemFont(ofSize: 15, weight: .semibold)
        let detailLabel = Design.caption(detail); detailLabel.preferredMaxLayoutWidth = Design.contentWidth - 130
        let texts = NSStackView(views: [titleLabel, detailLabel]); texts.orientation = .vertical; texts.alignment = .leading; texts.spacing = 3
        let mark = Design.symbol("checkmark.circle.fill", size: 20)
        let row = NSStackView(views: [icon, texts, mark]); row.spacing = 14; row.alignment = .centerY
        row.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(row)
        NSLayoutConstraint.activate([row.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 20), row.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -20),
                                     row.topAnchor.constraint(equalTo: card.topAnchor, constant: 16), row.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -16)])
        cards.append(card); marks.append(mark); stack.addArrangedSubview(card)
        if selected { self.selected = index }
        paint()
    }
    func select(_ index: Int) { selected = index; paint(); onSelect?(index) }
    private func paint() {
        for (i, card) in cards.enumerated() {
            let on = i == selected
            card.layer?.backgroundColor = (on ? Design.accent.withAlphaComponent(0.12) : NSColor.labelColor.withAlphaComponent(0.05)).cgColor
            card.layer?.borderWidth = on ? 1.5 : 0
            card.layer?.borderColor = Design.accent.withAlphaComponent(0.7).cgColor
            marks[i].isHidden = !on
        }
    }
}

/// A connection card: icon, title, detail, a status mark on the right and a body for fields and buttons.
final class ConnectCard: NSView {
    enum State { case pending, checking, done, problem }
    let body = NSStackView()
    private let mark = NSImageView()
    private let note = Design.caption("")
    private(set) var state = State.pending
    var onTap: (() -> Void)?
    private(set) var chosen = false
    private let header = NSStackView()
    convenience init(symbol: String, title: String, detail: String) {
        self.init(icon: Design.symbol(symbol, size: 22), title: title, detail: detail)
    }
    init(icon: NSImageView, title: String, detail: String) {
        super.init(frame: .zero)
        wantsLayer = true; layer?.cornerRadius = 16
        translatesAutoresizingMaskIntoConstraints = false
        widthAnchor.constraint(equalToConstant: Design.contentWidth).isActive = true
        icon.widthAnchor.constraint(equalToConstant: 34).isActive = true
        let titleLabel = NSTextField(labelWithString: title); titleLabel.font = .systemFont(ofSize: 15, weight: .semibold)
        let detailLabel = Design.caption(detail); detailLabel.preferredMaxLayoutWidth = Design.contentWidth - 150
        let texts = NSStackView(views: [titleLabel, detailLabel]); texts.orientation = .vertical; texts.alignment = .leading; texts.spacing = 3
        let spacer = NSView(); spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        mark.setContentHuggingPriority(.required, for: .horizontal)
        for view in [icon, texts, spacer, mark] { header.addArrangedSubview(view) }
        header.spacing = 14; header.alignment = .centerY
        body.orientation = .vertical; body.alignment = .leading; body.spacing = 10
        note.preferredMaxLayoutWidth = Design.contentWidth - 40
        let column = NSStackView(views: [header, body, note]); column.orientation = .vertical; column.alignment = .leading; column.spacing = 12
        column.translatesAutoresizingMaskIntoConstraints = false
        addSubview(column)
        NSLayoutConstraint.activate([column.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 20), column.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -20),
                                     column.topAnchor.constraint(equalTo: topAnchor, constant: 14), column.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -14),
                                     header.widthAnchor.constraint(equalTo: column.widthAnchor)])
        set(.pending, "")
    }
    required init?(coder: NSCoder) { nil }
    override func mouseDown(with event: NSEvent) { onTap?() }
    /// Controls shown on the title line, just before the status mark.
    func addTrailing(_ view: NSView) { header.insertArrangedSubview(view, at: header.arrangedSubviews.count - 1) }
    /// Highlights the card as the person's choice (accent) on top of its status.
    func choose(_ on: Bool) { chosen = on; set(state, noteText) }
    private var noteText: String { note.isHidden ? "" : note.stringValue }
    func set(_ state: State, _ text: String) {
        self.state = state
        let (name, color): (String, NSColor) = {
            switch state {
            case .pending: return ("circle", NSColor.tertiaryLabelColor)
            case .checking: return ("clock", NSColor.secondaryLabelColor)
            case .done: return ("checkmark.circle.fill", NSColor.systemGreen)
            case .problem: return ("exclamationmark.circle.fill", NSColor.systemOrange)
            }
        }()
        mark.image = NSImage(systemSymbolName: name, accessibilityDescription: nil)?.withSymbolConfiguration(.init(pointSize: 22, weight: .medium)); mark.contentTintColor = color
        note.stringValue = text; note.isHidden = text.isEmpty
        body.isHidden = body.arrangedSubviews.isEmpty
        if chosen {
            layer?.borderWidth = 2; layer?.borderColor = Design.accent.withAlphaComponent(0.8).cgColor
            layer?.backgroundColor = Design.accent.withAlphaComponent(0.10).cgColor
        } else {
            layer?.borderWidth = state == .done ? 1.5 : 0; layer?.borderColor = NSColor.systemGreen.withAlphaComponent(0.6).cgColor
            layer?.backgroundColor = (state == .done ? NSColor.systemGreen.withAlphaComponent(0.08) : NSColor.labelColor.withAlphaComponent(0.05)).cgColor
        }
    }
}

/// Calls back on every edit of a text field.
final class FieldWatcher: NSObject, NSTextFieldDelegate {
    private let handler: (String) -> Void
    init(_ handler: @escaping (String) -> Void) { self.handler = handler }
    func controlTextDidChange(_ notification: Notification) { handler((notification.object as? NSTextField)?.stringValue ?? "") }
}

final class ClickableView: NSView {
    private let handler: () -> Void
    init(_ handler: @escaping () -> Void) { self.handler = handler; super.init(frame: .zero) }
    required init?(coder: NSCoder) { nil }
    override func mouseDown(with event: NSEvent) { handler() }
}

/// A row in a list: symbol, title, detail and an action pill on the right.
func listRow(symbol: String, title: String, detail: String, action: String, _ handler: @escaping () -> Void) -> NSView {
    let icon = Design.symbol(symbol, size: 20)
    icon.widthAnchor.constraint(equalToConstant: 30).isActive = true
    let titleLabel = NSTextField(labelWithString: title); titleLabel.font = .systemFont(ofSize: 14, weight: .medium)
    let detailLabel = Design.caption(detail); detailLabel.preferredMaxLayoutWidth = 330
    let texts = NSStackView(views: [titleLabel, detailLabel]); texts.orientation = .vertical; texts.alignment = .leading; texts.spacing = 2
    let pill = PillButton(action, action: handler)
    let spacer = NSView(); spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
    let row = NSStackView(views: [icon, texts, spacer, pill]); row.spacing = 12; row.alignment = .centerY
    row.widthAnchor.constraint(equalToConstant: Design.contentWidth).isActive = true
    return row
}

/// Progress dots: one per step, the current one wider.
func progressDots(step: Int, total: Int) -> NSView {
    let row = NSStackView(); row.spacing = 6
    for i in 1...total {
        let dot = NSView(); dot.wantsLayer = true
        let on = i == step
        dot.layer?.cornerRadius = 3.5
        dot.layer?.backgroundColor = (on ? Design.accent : Design.accent.withAlphaComponent(0.25)).cgColor
        dot.translatesAutoresizingMaskIntoConstraints = false
        dot.widthAnchor.constraint(equalToConstant: on ? 24 : 8).isActive = true
        dot.heightAnchor.constraint(equalToConstant: 8).isActive = true
        dot.layer?.cornerRadius = 4
        row.addArrangedSubview(dot)
    }
    return row
}

/// One screen: badge, title, lede, content and a footer with progress and buttons, on a glass card.
final class Screen: NSView {
    /// Objects the screen's controls depend on but do not own (option groups): kept for the screen's lifetime.
    var retained: [AnyObject] = []
    let content = NSStackView()
    let buttons = NSStackView()
    let note = Design.caption("")
    let glass = Design.glass(cornerRadius: 28)
    let titleLabel: NSTextField
    let ledeLabel: NSTextField
    /// `symbol` nil draws no badge; `centered` lays the screen out as a cover: everything on the centre line, no progress dots.
    init(symbol: String?, tint: NSColor = Design.accent, title: String, lede: String, step: Int, total: Int, centered: Bool = false) {
        titleLabel = Design.title(title)
        ledeLabel = Design.body(lede, size: 15, secondary: true)
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        addSubview(glass)
        let side: NSLayoutConstraint.Attribute = centered ? .centerX : .leading
        let column = NSStackView(); column.orientation = .vertical; column.alignment = side; column.spacing = 22
        if let symbol = symbol { column.addArrangedSubview(Design.badge(symbol, tint: tint)) }
        if centered { titleLabel.alignment = .center; ledeLabel.alignment = .center }
        let header = NSStackView(views: [titleLabel, ledeLabel]); header.orientation = .vertical; header.alignment = side; header.spacing = centered ? 16 : 8
        column.addArrangedSubview(header)
        content.orientation = .vertical; content.alignment = side; content.spacing = 14
        column.addArrangedSubview(content)
        note.isHidden = true
        column.addArrangedSubview(note)
        buttons.spacing = 10
        if centered {
            column.addArrangedSubview(buttons)
            column.setCustomSpacing(40, after: content)
        } else {
            let footer = NSStackView(); footer.alignment = .centerY
            footer.widthAnchor.constraint(equalToConstant: Design.contentWidth).isActive = true
            let dots = step > 0 ? progressDots(step: step, total: total) : NSView()
            let spacer = NSView(); spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
            footer.addArrangedSubview(dots); footer.addArrangedSubview(spacer); footer.addArrangedSubview(buttons)
            column.addArrangedSubview(footer)
            column.setCustomSpacing(34, after: content)
        }
        let vertical: CGFloat = centered ? 72 : 46
        Design.place(column, in: glass, insets: NSEdgeInsets(top: vertical, left: Design.inset, bottom: centered ? 64 : 40, right: Design.inset))
        NSLayoutConstraint.activate([glass.centerXAnchor.constraint(equalTo: centerXAnchor), glass.centerYAnchor.constraint(equalTo: centerYAnchor),
                                     glass.widthAnchor.constraint(equalToConstant: Design.cardWidth)])
    }
    required init?(coder: NSCoder) { nil }
    func add(_ view: NSView) { content.addArrangedSubview(view) }
    func say(_ text: String) { note.stringValue = text; note.isHidden = text.isEmpty }
}

// MARK: - GitHub

/// Connects a GitHub account from the installer with the device flow (a one-time code in the browser),
/// talks to the API for the repository and leaves the credential in the macOS keychain for git.
enum GitHubAuth {
    /// Public identifier of the «Second Brain Next» OAuth app registered by the product owner (not a secret).
    static let defaultClientID = "Ov23ctf8Voaa1bEeQQb7"
    static var clientID: String {
        (Bundle.main.object(forInfoDictionaryKey: "SBGitHubClientID") as? String).flatMap { $0.isEmpty ? nil : $0 }
            ?? ProcessInfo.processInfo.environment["SB_GITHUB_CLIENT_ID"] ?? defaultClientID
    }
    static func request(_ url: String, method: String = "GET", form: [String: String]? = nil, json: [String: Any]? = nil, token: String? = nil,
                        done: @escaping (Int, Any?) -> Void) {
        var request = URLRequest(url: URL(string: url)!); request.httpMethod = method; request.timeoutInterval = 25
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue("Second-Brain-Installer", forHTTPHeaderField: "User-Agent")
        if let token = token { request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization") }
        if let form = form {
            request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
            request.httpBody = form.map { OnboardingController.query($0.key) + "=" + OnboardingController.query($0.value) }.joined(separator: "&").data(using: .utf8)
        }
        if let json = json {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try? JSONSerialization.data(withJSONObject: json)
        }
        URLSession.shared.dataTask(with: request) { data, response, _ in
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            let body = data.flatMap { try? JSONSerialization.jsonObject(with: $0) }
            DispatchQueue.main.async { done(status, body) }
        }.resume()
    }
    /// Step 1 of the device flow: a code for the person and a code for us.
    static func startDevice(done: @escaping (_ userCode: String?, _ deviceCode: String?, _ verifyURL: String?, _ interval: Int, _ error: String?) -> Void) {
        request("https://github.com/login/device/code", method: "POST", form: ["client_id": clientID, "scope": "repo"]) { status, body in
            guard let dict = body as? [String: Any], let user = dict["user_code"] as? String, let device = dict["device_code"] as? String else {
                done(nil, nil, nil, 5, status == 0 ? "Sin conexión con GitHub. Comprueba internet e inténtalo de nuevo." : "GitHub no ha aceptado la conexión (respuesta \(status)). Revisa el identificador de la aplicación."); return
            }
            done(user, device, dict["verification_uri"] as? String ?? "https://github.com/login/device", dict["interval"] as? Int ?? 5, nil)
        }
    }
    /// Step 2: wait until the person authorises in the browser.
    static func waitForToken(deviceCode: String, interval: Int, retries: Int = 3, done: @escaping (String?, String?) -> Void) {
        request("https://github.com/login/oauth/access_token", method: "POST",
                form: ["client_id": clientID, "device_code": deviceCode, "grant_type": "urn:ietf:params:oauth:grant-type:device_code"]) { status, body in
            let dict = body as? [String: Any] ?? [:]
            if let token = dict["access_token"] as? String { done(token, nil); return }
            if status == 0, retries > 0 {  // a network blip while the person is in the browser: try again
                DispatchQueue.main.asyncAfter(deadline: .now() + .seconds(interval)) { waitForToken(deviceCode: deviceCode, interval: interval, retries: retries - 1, done: done) }; return
            }
            switch dict["error"] as? String ?? "" {
            case "authorization_pending": DispatchQueue.main.asyncAfter(deadline: .now() + .seconds(interval)) { waitForToken(deviceCode: deviceCode, interval: interval, done: done) }
            case "slow_down": DispatchQueue.main.asyncAfter(deadline: .now() + .seconds(interval + 5)) { waitForToken(deviceCode: deviceCode, interval: interval + 5, done: done) }
            case "expired_token": done(nil, "El código ha caducado. Pulsa Conectar para obtener otro.")
            case "access_denied": done(nil, "Has cancelado la autorización en GitHub. Pulsa Conectar para intentarlo de nuevo.")
            default: done(nil, "GitHub no ha completado la conexión: " + ((dict["error_description"] as? String) ?? "respuesta inesperada."))
            }
        }
    }
    static func login(token: String, done: @escaping (String?) -> Void) {
        request("https://api.github.com/user", token: token) { _, body in done((body as? [String: Any])?["login"] as? String) }
    }
    /// The credential git will use, stored where Apple's git looks for it.
    static func security(_ arguments: [String]) -> Int32 {
        let process = Process(); process.executableURL = URL(fileURLWithPath: "/usr/bin/security"); process.arguments = arguments
        process.standardOutput = Pipe(); process.standardError = Pipe()
        guard (try? process.run()) != nil else { return -1 }
        process.waitUntilExit(); return process.terminationStatus
    }
    static func storeInKeychain(login: String, token: String) -> Bool {
        // Older entries of this same account (an old token) would be picked up by git first: remove only those.
        // Credentials of other GitHub accounts the person uses are never touched.
        for _ in 0..<5 where security(["delete-internet-password", "-a", login, "-s", "github.com", "-r", "htps"]) == 0 {}
        // Trust git's keychain helpers so reading the token does not pop a system dialog.
        let helpers = ["/Library/Developer/CommandLineTools/usr/libexec/git-core/git-credential-osxkeychain",
                       "/Applications/Xcode.app/Contents/Developer/usr/libexec/git-core/git-credential-osxkeychain",
                       "/Applications/GitHub Desktop.app/Contents/Resources/app/git/libexec/git-core/git-credential-osxkeychain"].filter { FileManager.default.isExecutableFile(atPath: $0) }
        var arguments = ["add-internet-password", "-a", login, "-s", "github.com", "-r", "htps", "-l", "github.com", "-w", token, "-U"]
        for helper in helpers { arguments += ["-T", helper] }
        return security(arguments) == 0
    }
    /// The person's own repositories, most recently updated first.
    static func repositories(token: String, done: @escaping ([[String: Any]]) -> Void) {
        request("https://api.github.com/user/repos?affiliation=owner&per_page=100&sort=updated", token: token) { _, body in done(body as? [[String: Any]] ?? []) }
    }
    /// A Second Brain data repository keeps its events under `data/`.
    static func holdsSecondBrain(token: String, fullName: String, done: @escaping (Bool) -> Void) {
        request("https://api.github.com/repos/\(fullName)/contents/data/identity.json", token: token) { status, _ in done(status == 200) }
    }
    /// Creates the private data repository, or reuses it when it already exists and is empty.
    static func createRepository(token: String, login: String, name: String, done: @escaping (_ cloneURL: String?, _ error: String?) -> Void) {
        request("https://api.github.com/user/repos", method: "POST", json: ["name": name, "private": true, "auto_init": false, "description": "Memoria de mi second brain"], token: token) { status, body in
            if status == 201, let dict = body as? [String: Any], let url = dict["clone_url"] as? String { done(url, nil); return }
            if status == 422 {
                let slug = name.replacingOccurrences(of: " ", with: "-")
                request("https://api.github.com/repos/\(login)/\(slug)", token: token) { status, body in
                    guard status == 200, let dict = body as? [String: Any], let url = dict["clone_url"] as? String else { done(nil, "Ya existe un repositorio con ese nombre y no he podido leerlo. Prueba con otro nombre."); return }
                    if (dict["size"] as? Int ?? 0) == 0 && (dict["private"] as? Bool ?? false) { done(url, nil) }
                    else { done(nil, "Ya tienes un repositorio «\(slug)» con contenido. Elige otro nombre para la memoria nueva.") }
                }
                return
            }
            let message = ((body as? [String: Any])?["message"] as? String) ?? "respuesta \(status)"
            done(nil, status == 0 ? "Sin conexión con GitHub. Comprueba internet e inténtalo de nuevo." : "GitHub no ha podido crear el repositorio: " + message)
        }
    }
}

// MARK: - Controller

final class OnboardingController: NSObject, NSApplicationDelegate {
    var window: NSWindow!
    let background = BubbleBackground(frame: .zero)
    let container = NSView()
    var current: NSView?
    var state = OnboardingState()
    let total = 8
    var testRoot: String? { ProcessInfo.processInfo.environment["SB_SETUP_TEST_ROOT"] }
    /// A preparation is running; a second click must not start another.
    var preparing = false
    /// Device-flow generation: callbacks from an abandoned screen are ignored.
    var flowGeneration = 0
    func startPreparing() { guard !preparing else { return }; preparing = true; show(prepare()) }

    func applicationDidFinishLaunching(_ notification: Notification) {
        signal(SIGPIPE, SIG_IGN)
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 840, height: 940), styleMask: [.titled, .closable, .miniaturizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.title = "Second Brain"; window.titlebarAppearsTransparent = true; window.titleVisibility = .hidden
        window.isMovableByWindowBackground = true
        window.center()
        for view in [background, container] {
            view.translatesAutoresizingMaskIntoConstraints = false
            window.contentView!.addSubview(view)
            NSLayoutConstraint.activate([view.leadingAnchor.constraint(equalTo: window.contentView!.leadingAnchor), view.trailingAnchor.constraint(equalTo: window.contentView!.trailingAnchor),
                                         view.topAnchor.constraint(equalTo: window.contentView!.topAnchor), view.bottomAnchor.constraint(equalTo: window.contentView!.bottomAnchor)])
        }
        if let folder = ProcessInfo.processInfo.environment["SB_SCREENSHOTS"] {
            window.appearance = NSAppearance(named: .aqua)
            window.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true)
            capture(to: URL(fileURLWithPath: folder))
            NSApp.terminate(nil)
            return
        }
        show(intro())
        window.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true)
    }

    /// Renders every screen to PNG for documentation; no runtime call, no journey.
    func capture(to folder: URL) {
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        state.parentFolder = URL(fileURLWithPath: "/Users/ana/Documents")  // fictitious person: no personal path in documentation
        state.dropboxFolder = OnboardingController.findDropbox()
        let screens: [(String, () -> Screen)] = [("00-portada", intro), ("01-bienvenida", welcome),
                                                  ("01a-crear-espacio", { self.state.spaceChoice = "create"; return self.welcome() }),
                                                  ("01b-donde-esta", { self.state.spaceChoice = "locate"; return self.welcome() }),
                                                  ("01b-donde-esta-por-clic", { self.resetChoice(); let s = self.welcome()
                                                      // Proof that the cards answer a real click: tap the first one and expect the locator.
                                                      func firstClickable(_ view: NSView) -> ClickableView? { if let v = view as? ClickableView { return v }; for sub in view.subviews { if let f = firstClickable(sub) { return f } }; return nil }
                                                      firstClickable(s)?.mouseDown(with: NSEvent()); return s }),
                                                  ("01c-espacio-en-este-mac", { self.state.spaceChoice = "existing"; self.state.instance = self.state.parentFolder.appendingPathComponent("Mi Second Brain"); let s = self.welcome(); self.state.instance = nil; return s }),
                                                  ("01d-espacio-en-la-nube", { self.state.spaceChoice = "cloud"; let s = self.welcome(); self.state.spaceChoice = nil; return s }),
                                                  ("01f-version-anterior", { self.state.spaceChoice = "migrate"; self.state.legacyRoot = self.state.parentFolder.appendingPathComponent("second-brain-ivan"); self.state.spaceName = "second-brain-ivan 5.0"; let s = self.welcome(); self.resetChoice(); self.state.spaceName = "Mi Second Brain"; return s }),
                                                  ("01e-nube-comprobada", { self.state.spaceChoice = "cloud"; self.state.gitLogin = "ivan"; self.state.gitRepository = "https://github.com/ivan/Second-Brain.git"; self.state.gitVerified = true; self.state.spaceName = "Second-Brain"; let s = self.welcome(); self.state.spaceChoice = nil; self.state.gitLogin = ""; self.state.gitVerified = false; self.state.gitRepository = ""; self.state.spaceName = "Mi Second Brain"; return s }), ("02-local-o-varios-equipos", mode),
                                                  ("03-nube", { self.state.cloud = true; self.state.dropboxFolder = OnboardingController.findDropbox(); self.state.dropboxReady = true; let s = self.cloud(); self.state.cloud = false; self.state.dropboxReady = false; return s }),
                                                  ("03b-nube-conectada", { self.state.cloud = true; self.state.dropboxFolder = OnboardingController.findDropbox(); self.state.dropboxReady = true; self.state.gitLogin = "ivan"; self.state.gitRepository = "https://github.com/ivan/Second-Brain.git"; self.state.gitVerified = true; let s = self.cloud(); self.state.cloud = false; self.state.dropboxReady = false; self.state.gitLogin = ""; self.state.gitRepository = ""; self.state.gitVerified = false; return s }),
                                                  ("05-entorno", environment),
                                                  ("05b-entorno-sin-codex", { OnboardingController.clientOverride = ["claude"]; self.state.chosenClients = []; let s = self.environment(); OnboardingController.clientOverride = nil; self.state.chosenClients = []; return s }),
                                                  ("05c-entorno-antigravity", { OnboardingController.clientOverride = ["antigravity"]; self.state.chosenClients = []; let s = self.environment(); OnboardingController.clientOverride = nil; self.state.chosenClients = []; return s }),
                                                  ("06-permisos", permissions),
                                                  ("07-permisos-mac", macPermissions),
                                                  ("07b-permisos-mac-parcial", { self.state.macGranted = ["chrome", "disk"]; let s = self.macPermissions(); self.state.macGranted = []; return s }),
                                                  ("08-preparando", { self.prepare(preview: true) }),
                                                  ("09-listo", { self.state.spaceChoice = "create"; let s = self.ready(); self.state.spaceChoice = nil; return s }),
                                                  ("09b-listo-migrado", { self.state.spaceChoice = "existing"; let s = self.ready(); self.state.spaceChoice = nil; return s }),
                                                  ("09d-listo-antigravity", { let previous = self.state.clients; self.state.clients = "antigravity"; self.state.spaceChoice = "create"; let s = self.ready(); self.state.spaceChoice = nil; self.state.clients = previous; return s }),
                                                  ("09c-listo-desde-4-3-1", { self.state.spaceChoice = "migrate"; self.state.migrationSummary = "1.355 notas, 454 fuentes, 103 encargos y 7 capacidades traídas de 4.3.1."; let s = self.ready(); self.resetChoice(); return s })]
        for (name, make) in screens {
            show(make(), instant: true)
            window.layoutIfNeeded(); window.contentView!.layoutSubtreeIfNeeded()
            RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.7))
            let view = window.contentView!
            view.displayIfNeeded()
            guard let cached = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { continue }
            view.cacheDisplay(in: view.bounds, to: cached)
            let composed = NSImage(size: view.bounds.size)
            composed.lockFocus()
            NSColor.windowBackgroundColor.setFill(); view.bounds.fill()
            cached.draw(in: view.bounds)
            composed.unlockFocus()
            if let tiff = composed.tiffRepresentation, let bitmap = NSBitmapImageRep(data: tiff),
               let data = bitmap.representation(using: .png, properties: [:]) {
                try? data.write(to: folder.appendingPathComponent(name + ".png"))
            }
        }
    }

    /// Fade and a short slide between screens so the journey feels like one flow.
    func show(_ screen: NSView, instant: Bool = false) {
        screen.alphaValue = 0
        container.addSubview(screen)
        NSLayoutConstraint.activate([screen.leadingAnchor.constraint(equalTo: container.leadingAnchor), screen.trailingAnchor.constraint(equalTo: container.trailingAnchor),
                                     screen.topAnchor.constraint(equalTo: container.topAnchor), screen.bottomAnchor.constraint(equalTo: container.bottomAnchor)])
        let previous = current
        current = screen
        if instant { previous?.removeFromSuperview(); screen.alphaValue = 1; return }
        screen.wantsLayer = true
        screen.layer?.transform = CATransform3DMakeTranslation(28, 0, 0)
        NSAnimationContext.runAnimationGroup({ context in
            context.duration = 0.4
            context.timingFunction = CAMediaTimingFunction(name: .easeOut)
            previous?.animator().alphaValue = 0
            screen.animator().alphaValue = 1
            screen.animator().layer?.transform = CATransform3DIdentity
        }, completionHandler: { previous?.removeFromSuperview() })
    }

    func primary(_ title: String, _ action: @escaping () -> Void) -> NSButton { PillButton(title, primary: true, action: action) }
    func secondary(_ title: String, symbol: String? = nil, _ action: @escaping () -> Void) -> NSButton { PillButton(title, symbol: symbol, action: action) }
    func quiet(_ title: String, _ action: @escaping () -> Void) -> NSButton { PillButton(title, action: action).quiet() }
    func link(_ title: String, symbol: String, _ url: String) -> NSButton {
        PillButton(title, symbol: symbol) { if let target = URL(string: url) { NSWorkspace.shared.open(target) } }
    }
    static func query(_ value: String) -> String {
        var allowed = CharacterSet.alphanumerics; allowed.insert(charactersIn: "-._")
        return value.addingPercentEncoding(withAllowedCharacters: allowed) ?? ""
    }

    // MARK: Screen 1 · welcome
    /// Cover: what the product is, in two lines, and one button. Nothing to fill in.
    func intro() -> Screen {
        let screen = Screen(symbol: nil, title: "Dile qué necesitas.\nTu second brain hace el resto.",
                            lede: "Second Brain es tu segundo cerebro inteligente: interactúa desde Codex, Claude Code o Antigravity y crea una base de conocimiento que aprende, trabaja y crece contigo.",
                            step: 0, total: total, centered: true)
        let text = NSMutableAttributedString(string: screen.titleLabel.stringValue)
        let paragraph = NSMutableParagraphStyle(); paragraph.alignment = .center; paragraph.lineSpacing = 4
        text.addAttributes([.font: NSFont.systemFont(ofSize: 36, weight: .bold), .foregroundColor: NSColor.labelColor, .paragraphStyle: paragraph], range: NSRange(location: 0, length: text.length))
        if let second = screen.titleLabel.stringValue.range(of: "Tu second brain hace el resto.") {
            text.addAttribute(.foregroundColor, value: Design.accent, range: NSRange(second, in: screen.titleLabel.stringValue))
        }
        screen.titleLabel.attributedStringValue = text
        screen.ledeLabel.preferredMaxLayoutWidth = Design.contentWidth - 60
        screen.buttons.addArrangedSubview(primary("Empezar") { [weak self] in self?.show(self!.welcome()) })
        return screen
    }

    /// Screen 2: an existing space (on this Mac or in the cloud) or a new one; each choice replaces the cards.
    func welcome() -> Screen {
        let screen = Screen(symbol: "brain.head.profile", title: "Crea tu base de conocimiento",
                            lede: "Elige dónde quieres alojar tu cerebro. Second Brain almacena, conecta y clasifica su contenido como lo hacen las neuronas de un cerebro humano.", step: 1, total: total)
        // First choice
        let cards = OptionCards()
        let chooser = NSStackView(); chooser.orientation = .vertical; chooser.alignment = .leading; chooser.spacing = 14
        cards.add(to: chooser, symbol: "folder.badge.gearshape", title: "Ya tengo un espacio", detail: "Está en este Mac o en la nube y quiero seguir usándolo aquí.", selected: false)
        cards.add(to: chooser, symbol: "plus.circle", title: "Crear un espacio", detail: "Empieza una base de conocimiento nueva en la ubicación que prefieras.", selected: false)
        cards.select(-1)
        screen.retained.append(cards)
        // Second choice, only after "Ya tengo un espacio"
        let places = OptionCards()
        let locator = NSStackView(); locator.orientation = .vertical; locator.alignment = .leading; locator.spacing = 14
        locator.addArrangedSubview(Design.heading("¿DÓNDE ESTÁ TU ESPACIO?"))
        places.add(to: locator, symbol: "desktopcomputer", title: "En este Mac", detail: "Elige su carpeta; no se borra ni reinicia nada.", selected: false)
        places.add(to: locator, symbol: "icloud.and.arrow.down", title: "En la nube", detail: "Lo creaste en otro equipo: lo traigo desde GitHub y Dropbox y este Mac queda sincronizado.", selected: false)
        places.add(to: locator, symbol: "clock.arrow.circlepath", title: "En la versión anterior", detail: "Traigo la memoria de tu Second Brain 4.3.1 a un espacio nuevo. Tu bóveda no se toca; solo necesita que no haya chats abiertos sobre ella.", selected: false)
        places.select(-1); locator.isHidden = true
        screen.retained.append(places)
        // Detail for "create" and "existing": name and location
        let name = Design.field(state.spaceName, placeholder: "Mi Second Brain")
        let location = Design.caption("")
        let change = secondary("Cambiar", symbol: "folder") {}
        let whereRow = NSStackView(views: [location, change]); whereRow.spacing = 14; whereRow.alignment = .centerY
        // Detail for "cloud": three cards: folder on this Mac, GitHub, Dropbox
        let folderCard = ConnectCard(symbol: "folder", title: "Carpeta en este Mac", detail: "Aquí se descargará tu cerebro. Por defecto, en Documentos; puedes elegir otra.")
        let changeFolder = secondary("Cambiar carpeta", symbol: "folder") {}
        folderCard.body.addArrangedSubview(changeFolder)
        let gitCard = ConnectCard(icon: Design.logo("github", size: 28), title: "GitHub", detail: "Tu second brain está en tu cuenta.")
        let connectGit = secondary("Conectar", symbol: "link") {}
        gitCard.addTrailing(connectGit)
        let account = Design.caption("")
        let code = NSTextField(labelWithString: ""); code.font = .monospacedSystemFont(ofSize: 24, weight: .bold); code.textColor = Design.accent; code.isHidden = true
        let picker = NSPopUpButton(); picker.controlSize = .large; picker.isHidden = true
        var pickerRepos: [[String: Any]] = []
        for view in [account, code, picker] { gitCard.body.addArrangedSubview(view) }
        let dropboxCard = ConnectCard(icon: Design.logo("dropbox", size: 28), title: "Dropbox", detail: "Por aquí llegan tus archivos pesados.")
        let checkDropbox = secondary("Comprobar", symbol: "arrow.clockwise") {}
        let chooseDropbox = secondary("Elegir carpeta", symbol: "folder") {}
        let dropboxHelp = link("Instalar Dropbox", symbol: "arrow.down.circle", "https://www.dropbox.com/install")
        let dropboxRow = NSStackView(views: [checkDropbox, chooseDropbox, dropboxHelp]); dropboxRow.spacing = 10
        dropboxCard.body.addArrangedSubview(dropboxRow)
        let detail = NSStackView(views: [name, folderCard, gitCard, dropboxCard, whereRow]); detail.orientation = .vertical; detail.alignment = .leading; detail.spacing = 14
        detail.isHidden = true
        screen.add(chooser); screen.add(locator); screen.add(detail)
        let next = primary("Continuar") { [weak self, weak screen, weak name] in
            guard let self = self, let name = name else { return }
            if self.state.spaceChoice == "create" || self.state.spaceChoice == "migrate" {
                let chosen = name.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
                guard !chosen.isEmpty, !chosen.contains("/"), chosen != ".", chosen != ".." else { screen?.say("Escribe un nombre sencillo para tu espacio."); return }
                let target = self.state.parentFolder.appendingPathComponent(chosen)
                guard !FileManager.default.fileExists(atPath: target.appendingPathComponent("instance.json").path) else {
                    screen?.say("En \(target.path) ya hay un espacio. Elige «Ya tengo un espacio» para usarlo, o cambia el nombre."); return
                }
                self.state.spaceName = chosen; self.state.instance = nil
            }
            if self.state.spaceChoice == "cloud" {
                guard self.state.gitVerified, !self.state.gitRepository.isEmpty else { return }
                self.state.cloud = true; self.state.recoverFromGit = true; self.state.instance = nil
                self.show(self.environment()); return
            }
            self.state.recoverFromGit = false
            self.show(self.state.spaceChoice == "existing" ? self.environment() : self.mode())
        }
        next.isEnabled = false
        func paintDropbox() {
            if let folder = state.dropboxFolder {
                let originals = folder.appendingPathComponent("Second Brain/\(originalsName)-originales")
                let found = FileManager.default.fileExists(atPath: originals.path)
                dropboxCard.set(.done, found ? "Dropbox conectado y originales de «\(originalsName)» encontrados en \(folder.lastPathComponent)."
                                              : "Dropbox conectado (\(folder.lastPathComponent)). Los originales llegarán cuando Dropbox termine de copiarlos.")
            } else {
                dropboxCard.set(.problem, "No encuentro Dropbox en este Mac. Instálalo e inicia sesión, o elige su carpeta si está en otro sitio.")
            }
            checkDropbox.isHidden = state.dropboxFolder != nil; dropboxHelp.isHidden = state.dropboxFolder != nil
            next.isEnabled = state.gitVerified && state.dropboxFolder != nil
        }
        func refreshDropbox() { state.dropboxFolder = OnboardingController.findDropbox(); paintDropbox() }
        func paintFolder() {
            let target = state.gitVerified ? "\(state.parentFolder.path)/\(state.spaceName)" : "\(state.parentFolder.path) (el nombre se toma del repositorio)"
            folderCard.set(.done, "Se descargará en \(target).")
        }
        func paintGit() {
            let connected = !state.gitLogin.isEmpty
            connectGit.isHidden = state.gitVerified
            account.stringValue = connected ? "Conectado como @\(state.gitLogin)." : "Pulsa Conectar y entra con la cuenta de GitHub que usaste en tu otro equipo. Buscaré tu second brain por ti."
            if state.gitVerified {
                let repo = (state.gitRepository.split(separator: "/").last.map(String.init) ?? "").replacingOccurrences(of: ".git", with: "")
                gitCard.set(.done, "Encontrado: «\(repo)» en @\(state.gitLogin). Este Mac puede leerlo."); picker.isHidden = true
            } else { gitCard.set(.pending, "") }
            next.isEnabled = state.gitVerified && state.dropboxFolder != nil
        }
        func reveal(name showName: Bool, cloud: Bool) {
            chooser.isHidden = true; locator.isHidden = true; detail.isHidden = false
            name.isHidden = !showName
            folderCard.isHidden = !cloud; gitCard.isHidden = !cloud; dropboxCard.isHidden = !cloud; whereRow.isHidden = cloud
            screen.say("")
        }
        func showCreate() {
            resetChoice(); state.spaceChoice = "create"
            reveal(name: true, cloud: false)
            location.stringValue = "Se guardará en \(state.parentFolder.path)"
            next.isEnabled = true
        }
        func showExisting(_ root: URL) {
            resetChoice(); state.spaceChoice = "existing"; state.instance = root; state.spaceName = root.lastPathComponent
            reveal(name: false, cloud: false)
            location.stringValue = "Tu espacio está en \(root.path)"
            next.isEnabled = true
        }
        func showMigrate(_ legacy: URL) {
            resetChoice(); state.spaceChoice = "migrate"; state.legacyRoot = legacy; state.instance = nil
            state.spaceName = legacy.lastPathComponent + " 5.0"
            name.stringValue = state.spaceName
            reveal(name: true, cloud: false)
            location.stringValue = "«\(legacy.lastPathComponent)» → \(state.parentFolder.lastPathComponent). Cierra antes los chats de 4.3.1."
            next.isEnabled = true
        }
        func pickLegacy() {
            let panel = NSOpenPanel(); panel.canChooseDirectories = true; panel.canChooseFiles = false
            panel.message = "Selecciona la carpeta de tu Second Brain 4.3.1 (la que contiene memoria/ y sistema/)."
            panel.beginSheetModal(for: window) { [weak screen] response in
                guard response == .OK, let root = panel.url else { return }
                let fm = FileManager.default
                let instance = root.appendingPathComponent(".second-brain/instance.json")
                let version = ((try? Data(contentsOf: instance)).flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }?["product"] as? [String: Any])?["version"] as? String ?? ""
                guard fm.fileExists(atPath: root.appendingPathComponent("memoria/indice.md").path), version.hasPrefix("4.") else {
                    screen?.say(version.isEmpty ? "Esa carpeta no parece un Second Brain 4.3.1 (falta .second-brain/instance.json o memoria/indice.md). Prueba con otra."
                                                : "Esa carpeta es un Second Brain \(version); esta ruta migra bóvedas de la versión 4. Prueba con otra."); return
                }
                showMigrate(root)
            }
        }
        func showCloud() {
            state.spaceChoice = "cloud"; state.instance = nil
            reveal(name: false, cloud: true)
            paintFolder(); paintGit(); refreshDropbox()
        }
        func showLocator() {
            state.spaceChoice = "locate"
            chooser.isHidden = true; detail.isHidden = true; locator.isHidden = false; screen.say("")
        }
        func pickExisting() {
            let panel = NSOpenPanel(); panel.canChooseDirectories = true; panel.canChooseFiles = false
            panel.message = "Selecciona la carpeta de tu espacio."
            panel.beginSheetModal(for: window) { [weak screen] response in
                guard response == .OK, let root = panel.url else { return }
                guard FileManager.default.fileExists(atPath: root.appendingPathComponent("instance.json").path) else {
                    screen?.say("Esa carpeta no contiene un espacio de Second Brain. Prueba con otra."); return
                }
                showExisting(root)
            }
        }
        func pickParent() {
            let panel = NSOpenPanel(); panel.canChooseDirectories = true; panel.canChooseFiles = false; panel.canCreateDirectories = true
            panel.message = "Elige dónde conservar tu espacio."
            panel.beginSheetModal(for: window) { response in
                if response == .OK, let url = panel.url {
                    self.state.parentFolder = url
                    if self.state.spaceChoice == "cloud" { paintFolder() }
                    else if self.state.spaceChoice == "migrate", let legacy = self.state.legacyRoot { location.stringValue = "«\(legacy.lastPathComponent)» → \(url.lastPathComponent). Cierra antes los chats de 4.3.1." }
                    else { location.stringValue = "Se guardará en \(url.path)" }
                }
            }
        }
        // Editing the link undoes a previous check.
        func adopt(_ repo: [String: Any]) {
            guard let url = repo["clone_url"] as? String else { return }
            gitCard.set(.checking, "Comprobando que este Mac puede leerlo…")
            checkRepository(withLogin(url)) { [weak self] ok, text in
                guard let self = self else { return }
                self.state.gitRepository = url; self.state.gitVerified = ok
                if ok { self.state.spaceName = OnboardingController.spaceName(from: url); paintGit(); paintFolder(); paintDropbox() }
                else { gitCard.set(.problem, text) }
            }
        }
        func offer(_ repos: [[String: Any]], prompt: String) {
            pickerRepos = repos
            picker.removeAllItems(); picker.addItem(withTitle: prompt)
            for repo in repos { picker.addItem(withTitle: (repo["name"] as? String ?? "") + ((repo["private"] as? Bool ?? false) ? "" : " (público)")) }
            picker.isHidden = false
        }
        func findSecondBrain() {
            gitCard.set(.checking, "Buscando tu second brain en la cuenta de @\(state.gitLogin)…")
            GitHubAuth.repositories(token: state.gitToken) { [weak self] repos in
                guard let self = self else { return }
                let candidates = Array(repos.prefix(40)); var found: [[String: Any]] = []
                let group = DispatchGroup()
                for repo in candidates {
                    guard let fullName = repo["full_name"] as? String else { continue }
                    group.enter()
                    GitHubAuth.holdsSecondBrain(token: self.state.gitToken, fullName: fullName) { yes in if yes { found.append(repo) }; group.leave() }
                }
                group.notify(queue: .main) {
                    if found.count == 1 { adopt(found[0]) }
                    else if found.count > 1 { gitCard.set(.pending, "He encontrado varios second brain en tu cuenta. Elige el tuyo."); offer(found, prompt: "Elige tu second brain…") }
                    else { gitCard.set(.problem, "No encuentro ningún second brain en la cuenta @\(self.state.gitLogin). Si está en otra cuenta, pulsa Conectar y entra con ella; si quieres, elige un repositorio a mano."); offer(repos, prompt: "Elegir a mano…") }
                }
            }
        }
        (connectGit as? PillButton)?.retarget { [weak self] in
            guard let self = self else { return }
            self.state.gitVerified = false
            self.connectGitHub(card: gitCard, connect: connectGit, code: code) { ok in guard ok else { return }; paintGit(); findSecondBrain() }
        }
        class PickerTarget: NSObject { let handler: (Int) -> Void; init(_ handler: @escaping (Int) -> Void) { self.handler = handler }; @objc func fire(_ sender: NSPopUpButton) { handler(sender.indexOfSelectedItem) } }
        let pickerTarget = PickerTarget { index in if index > 0, index - 1 < pickerRepos.count { adopt(pickerRepos[index - 1]) } }
        picker.target = pickerTarget; picker.action = #selector(PickerTarget.fire(_:))
        objc_setAssociatedObject(picker, "target", pickerTarget, .OBJC_ASSOCIATION_RETAIN)
        (changeFolder as? PillButton)?.retarget { pickParent() }
        (checkDropbox as? PillButton)?.retarget { refreshDropbox() }
        (chooseDropbox as? PillButton)?.retarget { [weak self] in
            guard let self = self else { return }
            let panel = NSOpenPanel(); panel.canChooseDirectories = true; panel.canChooseFiles = false
            panel.message = "Selecciona tu carpeta de Dropbox."
            panel.beginSheetModal(for: self.window) { response in
                if response == .OK, let url = panel.url { self.state.dropboxFolder = url; paintDropbox() }
            }
        }
        cards.onSelect = { index in index == 0 ? showLocator() : showCreate() }
        places.onSelect = { index in index == 0 ? pickExisting() : index == 1 ? showCloud() : pickLegacy() }
        (change as? PillButton)?.retarget { [weak self] in self?.state.spaceChoice == "existing" ? pickExisting() : pickParent() }
        // Coming back to this screen restores what was chosen before.
        switch state.spaceChoice {
        case "existing": if let root = state.instance { showExisting(root) }
        case "create": showCreate()
        case "cloud": showCloud()
        case "locate": showLocator()
        case "migrate": if let legacy = state.legacyRoot { showMigrate(legacy) }
        default: break
        }
        screen.buttons.addArrangedSubview(quiet("Atrás") { [weak self] in
            guard let self = self else { return }
            if chooser.isHidden { self.resetChoice(); self.show(self.welcome()) } else { self.show(self.intro()) }
        })
        screen.buttons.addArrangedSubview(next)
        return screen
    }
    /// Forget everything a previous choice on screen 2 left behind.
    func resetChoice() {
        state.spaceChoice = nil; state.instance = nil; state.cloud = false; state.recoverFromGit = false
        state.gitRepository = ""; state.gitVerified = false; state.dropboxReady = false
        state.legacyRoot = nil; state.migrationSummary = ""; state.migrationDone = false
    }

    /// The remote as git will use it: the GitHub login goes in the URL (a user name, never a secret) so the
    /// keychain returns this account's token even when the Mac also stores another GitHub account.
    func withLogin(_ url: String) -> String {
        guard !state.gitLogin.isEmpty, url.hasPrefix("https://github.com/") else { return url }
        return "https://" + state.gitLogin + "@github.com/" + String(url.dropFirst("https://github.com/".count))
    }
    /// Git on this Mac without triggering the Command Line Tools dialog: GitHub Desktop's own git first, Apple's only when the tools exist.
    static func gitExecutable() -> String? {
        for candidate in ["/Library/Developer/CommandLineTools/usr/bin/git", "/Applications/Xcode.app/Contents/Developer/usr/bin/git",
                          "/Applications/GitHub Desktop.app/Contents/Resources/app/git/bin/git"] where FileManager.default.isExecutableFile(atPath: candidate) { return candidate }
        return nil
    }
    /// Reads the repository's branch list from this Mac. Never prompts: a missing credential is reported, not asked for.
    func checkRepository(_ url: String, completion: @escaping (Bool, String) -> Void) {
        DispatchQueue.global().async {
            let finish: (Bool, String) -> Void = { ok, text in DispatchQueue.main.async { completion(ok, text) } }
            guard let git = OnboardingController.gitExecutable() else {
                finish(false, "Este Mac todavía no tiene Git. Instala GitHub Desktop, inicia sesión y vuelve a comprobar."); return
            }
            let process = Process(); process.executableURL = URL(fileURLWithPath: git)
            process.arguments = ["-c", "core.hooksPath=/dev/null", "-c", "credential.interactive=false", "-c", "credential.helper=osxkeychain", "ls-remote", "--heads", url]
            var environment = ProcessInfo.processInfo.environment
            environment["GIT_TERMINAL_PROMPT"] = "0"; environment["GIT_ASKPASS"] = "/usr/bin/false"; environment["LC_ALL"] = "C"; environment["GIT_CONFIG_NOSYSTEM"] = "1"
            process.environment = environment
            let out = Pipe(), err = Pipe(); process.standardOutput = out; process.standardError = err
            let done = DispatchGroup(); done.enter(); process.terminationHandler = { _ in done.leave() }
            do { try process.run() } catch { finish(false, "No he podido ejecutar Git en este Mac."); return }
            var outData = Data(), errData = Data()
            let readers = DispatchGroup()
            readers.enter(); DispatchQueue.global().async { outData = out.fileHandleForReading.readDataToEndOfFile(); readers.leave() }
            readers.enter(); DispatchQueue.global().async { errData = err.fileHandleForReading.readDataToEndOfFile(); readers.leave() }
            if done.wait(timeout: .now() + 25) == .timedOut { process.terminate(); finish(false, "GitHub no responde. Comprueba la conexión e inténtalo de nuevo."); return }
            readers.wait()
            let output = String(data: outData, encoding: .utf8) ?? ""
            let errors = String(data: errData, encoding: .utf8) ?? ""
            if process.terminationStatus == 0 {
                finish(true, output.contains("refs/heads/") ? "Repositorio comprobado: este Mac puede leerlo." : "Repositorio comprobado: está vacío y este Mac puede usarlo.")
            } else if errors.contains("Authentication") || errors.contains("could not read Username") || errors.contains("terminal prompts disabled") || errors.contains("403") {
                finish(false, "GitHub no deja leer este repositorio desde este Mac. Abre GitHub Desktop, inicia sesión con tu cuenta y vuelve a comprobar.")
            } else if errors.lowercased().contains("not found") {
                finish(false, "No encuentro ese repositorio. Revisa el enlace; si es privado, inicia sesión en GitHub Desktop.")
            } else if errors.contains("Could not resolve host") {
                finish(false, "Sin conexión con GitHub. Comprueba internet e inténtalo de nuevo.")
            } else {
                finish(false, "No he podido comprobarlo: " + String(errors.trimmingCharacters(in: .whitespacesAndNewlines).prefix(160)))
            }
        }
    }
    /// Device flow from a card: shows the code, opens GitHub, waits, stores the credential and reports the login.
    func connectGitHub(card: ConnectCard, connect: NSButton, code: NSTextField, done: @escaping (Bool) -> Void) {
        guard !GitHubAuth.clientID.isEmpty else { card.set(.problem, "Esta copia del instalador no tiene configurada la conexión con GitHub."); done(false); return }
        connect.isEnabled = false; card.set(.checking, "Pidiendo un código a GitHub…")
        flowGeneration += 1; let generation = flowGeneration
        GitHubAuth.startDevice { [weak self] userCode, deviceCode, verifyURL, interval, error in
            guard let self = self, generation == self.flowGeneration else { return }
            guard let userCode = userCode, let deviceCode = deviceCode, let verifyURL = verifyURL else { connect.isEnabled = true; card.set(.problem, error ?? "No he podido empezar."); done(false); return }
            NSPasteboard.general.clearContents(); NSPasteboard.general.setString(userCode, forType: .string)
            code.stringValue = userCode; code.isHidden = false
            card.set(.checking, "Introduce este código en la ventana de GitHub que se ha abierto (ya está copiado) y autoriza a Second Brain. Espero aquí.")
            NSWorkspace.shared.open(URL(string: verifyURL)!)
            GitHubAuth.waitForToken(deviceCode: deviceCode, interval: interval) { [weak self] token, error in
                guard let self = self, generation == self.flowGeneration else { return }
                code.isHidden = true; connect.isEnabled = true
                guard let token = token else { card.set(.problem, error ?? "Sin token."); done(false); return }
                GitHubAuth.login(token: token) { login in
                    guard let login = login else { card.set(.problem, "GitHub no me ha dicho quién eres. Inténtalo de nuevo."); done(false); return }
                    self.state.gitToken = token; self.state.gitLogin = login
                    if !GitHubAuth.storeInKeychain(login: login, token: token) { card.set(.problem, "No he podido guardar la credencial en el llavero del Mac."); done(false); return }
                    done(true)
                }
            }
        }
    }
    /// Folder name for a space recovered from a repository: the repository's name without the «-datos» suffix.
    static func spaceName(from repository: String) -> String {
        var name = repository.split(separator: "/").last.map(String.init) ?? "Mi Second Brain"
        if name.hasSuffix(".git") { name.removeLast(4) }
        if name.hasSuffix("-datos") { name.removeLast(6) }
        return name.isEmpty ? "Mi Second Brain" : name
    }

    func validRepository(_ raw: String, _ screen: Screen?) -> String? {
        let value = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        let https = value.hasPrefix("https://github.com/") && value.dropFirst("https://github.com/".count).split(separator: "/").count >= 2
        let ssh = value.hasPrefix("git@github.com:") && value.contains("/")
        guard https || ssh else { screen?.say("Pega el enlace completo del repositorio: https://github.com/tu-usuario/nombre-del-repositorio."); return nil }
        guard ssh || !value.dropFirst("https://".count).split(separator: "/", maxSplits: 1)[0].contains("@") else { screen?.say("El enlace no debe contener usuario ni contraseña."); return nil }
        return value
    }

    // MARK: Screen 2 · local or cloud
    func mode() -> Screen {
        let screen = Screen(symbol: "laptopcomputer.and.iphone", title: "¿Dónde vas a usarlo?",
                            lede: "Tu memoria vive en este Mac. Si trabajas en más de un ordenador, puede continuar donde lo dejaste: el texto viaja por GitHub y los archivos pesados por Dropbox. Ambos son privados.", step: 2, total: total)
        let cards = OptionCards()
        cards.add(to: screen.content, symbol: "desktopcomputer", title: "Solo en este Mac", detail: "Todo queda en este ordenador. Podrás activar la continuidad más adelante.", selected: !state.cloud)
        cards.add(to: screen.content, symbol: "cloud", title: "En varios equipos", detail: "GitHub para el texto y Dropbox para lo pesado. Te guío si aún no tienes cuenta; tú las creas, yo compruebo.", selected: state.cloud)
        screen.retained.append(cards)
        screen.buttons.addArrangedSubview(quiet("Atrás") { [weak self] in self?.state.cloud = cards.selected == 1; self?.show(self!.welcome()) })
        screen.buttons.addArrangedSubview(primary("Continuar") { [weak self] in
            guard let self = self else { return }
            self.state.cloud = cards.selected == 1
            self.show(self.state.cloud ? self.cloud() : self.environment())
        })
        return screen
    }

    // MARK: Screen 3 · cloud (new space): create the repository and the Dropbox folder
    static func findDropbox() -> URL? {
        let home = FileManager.default.homeDirectoryForCurrentUser
        var candidates = [home.appendingPathComponent("Dropbox")]
        let cloud = home.appendingPathComponent("Library/CloudStorage")
        if let names = try? FileManager.default.contentsOfDirectory(atPath: cloud.path) {
            candidates += names.filter { $0.hasPrefix("Dropbox") }.map { cloud.appendingPathComponent($0) }
        }
        return candidates.first { FileManager.default.fileExists(atPath: $0.path) }
    }
    /// The originals folder is named after the repository, so the Mac that creates and the Mac that recovers agree.
    var originalsName: String { state.gitRepository.isEmpty ? state.spaceName : OnboardingController.spaceName(from: state.gitRepository) }
    var originalsFolder: URL? { state.dropboxFolder?.appendingPathComponent("Second Brain/\(originalsName)-originales") }

    func cloud() -> Screen {
        let screen = Screen(symbol: "icloud", tint: NSColor(srgbRed: 0.0, green: 0.38, blue: 1.0, alpha: 1), title: "Conecta la nube",
                            lede: "Second Brain usa GitHub para guardar tu base de conocimiento y tenerla al día en todos tus dispositivos, y Dropbox para los archivos pesados. Los dos son privados: solo tú los ves.", step: 3, total: total)
        let next = primary("Continuar") { [weak self] in self?.show(self!.environment()) }
        // ---- Dropbox ----
        let dropboxCard = ConnectCard(icon: Design.logo("dropbox", size: 28), title: "Dropbox", detail: "Archivos pesados, entre equipos.")
        let dropboxDownload = link("Descargar", symbol: "arrow.down.circle", "https://www.dropbox.com/install")
        let dropboxCheck = secondary("Comprobar", symbol: "arrow.clockwise") {}
        let dropboxChoose = secondary("Elegir carpeta", symbol: "folder") {}
        let dropboxRow = NSStackView(views: [dropboxDownload, dropboxCheck, dropboxChoose]); dropboxRow.spacing = 8
        dropboxCard.addTrailing(dropboxRow)
        func paintDropbox() {
            if state.dropboxFolder != nil, !state.gitVerified {
                dropboxCard.set(.pending, "Dropbox encontrado. La carpeta de tu instancia se creará en cuanto GitHub esté conectado.")
                dropboxDownload.isHidden = true; dropboxCheck.isHidden = true
            } else if let folder = originalsFolder, state.dropboxReady {
                dropboxCard.set(.done, "Carpeta de tu instancia creada: \(folder.path.replacingOccurrences(of: FileManager.default.homeDirectoryForCurrentUser.path, with: "~")).")
                dropboxDownload.isHidden = true; dropboxCheck.isHidden = true
            } else if state.dropboxFolder != nil {
                dropboxCard.set(.problem, "Dropbox encontrado, pero no he podido crear la carpeta de tu instancia dentro. Elige otra carpeta de Dropbox.")
                dropboxDownload.isHidden = true; dropboxCheck.isHidden = false
            } else {
                dropboxCard.set(.pending, "")
                dropboxDownload.isHidden = false; dropboxCheck.isHidden = false
            }
            next.isEnabled = state.gitVerified && state.dropboxReady
        }
        func checkDropbox() {
            if state.dropboxFolder == nil { state.dropboxFolder = OnboardingController.findDropbox() }
            guard let folder = originalsFolder else { state.dropboxReady = false; dropboxCard.set(.problem, "No encuentro Dropbox en este Mac. Descárgalo, inicia sesión y vuelve a comprobar; o elige su carpeta si está en otro sitio."); next.isEnabled = false; return }
            guard state.gitVerified else { state.dropboxReady = false; paintDropbox(); return }
            state.dropboxReady = (try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)) != nil
            paintDropbox()
        }
        (dropboxCheck as? PillButton)?.retarget { checkDropbox() }
        (dropboxChoose as? PillButton)?.retarget { [weak self] in
            guard let self = self else { return }
            let panel = NSOpenPanel(); panel.canChooseDirectories = true; panel.canChooseFiles = false; panel.canCreateDirectories = true
            panel.message = "Selecciona tu carpeta de Dropbox."
            panel.beginSheetModal(for: self.window) { response in
                if response == .OK, let url = panel.url { self.state.dropboxFolder = url; self.state.dropboxReady = false; checkDropbox() }
            }
        }
        // ---- GitHub ----
        let gitCard = ConnectCard(icon: Design.logo("github", size: 28), title: "GitHub", detail: "Tu memoria, en privado.")
        let signup = link("Crear cuenta", symbol: "person.crop.circle.badge.plus", "https://github.com/signup")
        let connect = secondary("Conectar", symbol: "link") {}
        let gitRow = NSStackView(views: [signup, connect]); gitRow.spacing = 8
        gitCard.addTrailing(gitRow)
        let account = Design.caption("")
        let code = NSTextField(labelWithString: ""); code.font = .monospacedSystemFont(ofSize: 24, weight: .bold); code.textColor = Design.accent; code.isHidden = true
        let repoHeading = Design.heading("NOMBRE DE TU REPOSITORIO"); repoHeading.isHidden = true
        let repoName = Design.field("Second Brain", placeholder: "Second Brain", width: 300); repoName.isHidden = true
        let create = secondary("Crear repositorio", symbol: "plus.circle") {}; create.isHidden = true
        let repoRow = NSStackView(views: [repoName, create]); repoRow.spacing = 10; repoRow.alignment = .centerY
        let tools = Design.caption("Falta Git en este Mac. Instálalo con las herramientas de Apple (tarda unos minutos) y vuelve a comprobar.")
        let installTools = secondary("Instalar herramientas", symbol: "wrench.and.screwdriver") {
            let process = Process(); process.executableURL = URL(fileURLWithPath: "/usr/bin/xcode-select"); process.arguments = ["--install"]
            process.standardOutput = Pipe(); process.standardError = Pipe(); try? process.run()
        }
        let toolsRow = NSStackView(views: [tools, installTools]); toolsRow.spacing = 10; toolsRow.alignment = .centerY
        for view in [account, code, repoHeading, repoRow, toolsRow] { gitCard.body.addArrangedSubview(view) }
        gitCard.body.setCustomSpacing(4, after: repoHeading)
        func paintGit() {
            let connected = !state.gitLogin.isEmpty
            signup.isHidden = connected; connect.isHidden = connected
            account.stringValue = connected ? "Conectado como @\(state.gitLogin)." : "Cuenta: sin conectar. Si no tienes cuenta, créala primero; después pulsa Conectar."
            repoHeading.isHidden = !connected || state.gitVerified; repoRow.isHidden = !connected || state.gitVerified; create.isHidden = !connected || state.gitVerified
            toolsRow.isHidden = OnboardingController.gitExecutable() != nil
            if state.gitVerified {
                gitCard.set(.done, "Repositorio «\((state.gitRepository.split(separator: "/").last.map(String.init) ?? "").replacingOccurrences(of: ".git", with: ""))» creado y comprobado: este Mac puede leer y escribir.")
            } else if connected { gitCard.set(.pending, "") } else { gitCard.set(.pending, "") }
            next.isEnabled = state.gitVerified && state.dropboxReady
        }
        (connect as? PillButton)?.retarget { [weak self] in
            guard let self = self else { return }
            self.connectGitHub(card: gitCard, connect: connect, code: code) { ok in
                guard ok else { return }
                paintGit(); gitCard.set(.pending, "Cuenta conectada. Ahora crea el repositorio donde vivirá tu memoria; el nombre ya está puesto, cámbialo si quieres.")
            }
        }
        (create as? PillButton)?.retarget { [weak self] in
            guard let self = self else { return }
            let name = repoName.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !name.isEmpty else { gitCard.set(.problem, "Escribe un nombre para el repositorio."); return }
            create.isEnabled = false; gitCard.set(.checking, "Creando el repositorio privado en tu cuenta…")
            GitHubAuth.createRepository(token: self.state.gitToken, login: self.state.gitLogin, name: name) { url, error in
                guard let url = url else { create.isEnabled = true; gitCard.set(.problem, error ?? "No se pudo crear."); return }
                self.state.gitRepository = url
                gitCard.set(.checking, "Comprobando que este Mac puede usarlo…")
                self.checkRepository(self.withLogin(url)) { ok, text in
                    create.isEnabled = true
                    self.state.gitVerified = ok
                    if ok { paintGit(); checkDropbox() } else { gitCard.set(.problem, text) }
                }
            }
        }
        screen.add(dropboxCard); screen.add(gitCard)
        if ProcessInfo.processInfo.environment["SB_SCREENSHOTS"] == nil, !state.dropboxReady { state.dropboxFolder = OnboardingController.findDropbox(); if state.dropboxFolder != nil { checkDropbox() } else { paintDropbox() } } else { paintDropbox() }
        paintGit()
        screen.add(Design.caption("Podrás continuar cuando los dos estén en verde: entonces tu memoria se sincroniza sola desde el primer momento."))
        screen.buttons.addArrangedSubview(quiet("Atrás") { [weak self] in self?.show(self!.mode()) })
        screen.buttons.addArrangedSubview(next)
        return screen
    }

    // MARK: Screen 5 · permissions
    static var clientOverride: [String]?
    static let antigravityBundleID = "com.google.GeminiMacOS"
    static let antigravityAppBundleIDs = ["com.google.antigravity", "com.google.antigravity-ide"]
    static let antigravityFallbackURLs = [
        URL(fileURLWithPath: "/Applications/Antigravity.app", isDirectory: true),
        URL(fileURLWithPath: "/Applications/Antigravity IDE.app", isDirectory: true),
    ]
    static func antigravityApp() -> URL? {
        if let gemini = NSWorkspace.shared.urlForApplication(withBundleIdentifier: antigravityBundleID) { return gemini }
        for bundleID in antigravityAppBundleIDs {
            if let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: bundleID) { return app }
        }
        return antigravityFallbackURLs.first { FileManager.default.fileExists(atPath: $0.path) }
    }
    static func installedClients() -> [String] {
        if let forced = clientOverride { return forced }
        var found: [String] = []
        if NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.openai.codex") != nil { found.append("codex") }
        if NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.anthropic.claudefordesktop") != nil { found.append("claude") }
        if antigravityApp() != nil { found.append("antigravity") }
        return found
    }
    static func clientSelection(_ selected: Set<String>) -> String {
        switch selected {
        case ["codex", "claude"]: return "both"
        case ["codex", "antigravity"]: return "codex+antigravity"
        case ["claude", "antigravity"]: return "claude+antigravity"
        case ["codex", "claude", "antigravity"]: return "all"
        default: return selected.first ?? "both"
        }
    }
    static func clients(for selection: String) -> [String] {
        switch selection {
        case "both": return ["codex", "claude"]
        case "all": return ["codex", "claude", "antigravity"]
        case "codex+antigravity": return ["codex", "antigravity"]
        case "claude+antigravity": return ["claude", "antigravity"]
        case "codex", "claude", "antigravity": return [selection]
        default: return ["codex", "claude"]
        }
    }
    static func clientName(_ client: String) -> String {
        switch client {
        case "codex": return "Codex"
        case "claude": return "Claude Code"
        default: return "Antigravity"
        }
    }
    /// Screen 5 · the client(s) Second Brain works through. At least one installed and chosen to continue.
    func environment() -> Screen {
        let screen = Screen(symbol: "macwindow.on.rectangle", tint: .systemIndigo, title: "Instala el entorno de trabajo",
                            lede: "Second Brain puede trabajar desde Codex, Claude Code y Antigravity. Elige uno o combina los que vas a usar.", step: 4, total: total)
        let specs: [(String, String, String, String, String)] = [
            ("claude", "Claude Code", "", "De Anthropic.", "https://claude.com/download"),
            ("codex", "Codex", "", "De OpenAI (ChatGPT).", "https://openai.com/codex/"),
            ("antigravity", "Antigravity", "", "De Google. Disponible en Gemini o en la app independiente.", "https://antigravity.google/download")]
        var cards: [String: ConnectCard] = [:]
        var downloads: [String: NSButton] = [:]
        var checks: [String: NSButton] = [:]
        var installed = OnboardingController.installedClients()
        let next = primary("Continuar") { [weak self] in
            guard let self = self else { return }
            self.state.clients = OnboardingController.clientSelection(self.state.chosenClients)
            self.show(self.permissions())
        }
        func paint() {
            installed = OnboardingController.installedClients()
            for (id, card) in cards {
                let found = installed.contains(id)
                if !found { state.chosenClients.remove(id) }
                card.set(found ? .done : .pending, found ? "Instalado en este Mac." + (state.chosenClients.contains(id) ? " Lo usarás con Second Brain." : " Pulsa la tarjeta para usarlo.")
                                                       : "No instalado. Descárgalo, instálalo y pulsa Comprobar.")
                card.choose(state.chosenClients.contains(id))
                downloads[id]?.isHidden = found; checks[id]?.isHidden = found
            }
            next.isEnabled = !state.chosenClients.isEmpty
        }
        for (id, title, _, detail, url) in specs {
            let icon = id == "antigravity" ? Design.symbol("sparkles", size: 28) : Design.logo(id, size: 28)
            let card = ConnectCard(icon: icon, title: title, detail: detail)
            let check = secondary("Comprobar", symbol: "arrow.clockwise") { paint() }
            let download = link("Descargar", symbol: "arrow.down.circle", url)
            downloads[id] = download; checks[id] = check
            let row = NSStackView(views: [download, check]); row.spacing = 8
            card.addTrailing(row)
            card.onTap = { [weak self] in
                guard let self = self, installed.contains(id) else { return }
                if self.state.chosenClients.contains(id) { self.state.chosenClients.remove(id) } else { self.state.chosenClients.insert(id) }
                paint()
            }
            cards[id] = card; screen.add(card)
        }
        if state.chosenClients.isEmpty { state.chosenClients = Set(installed) }
        paint()
        screen.add(Design.caption("Si no tienes ninguno, descarga uno, instálalo y pulsa Comprobar: la tarjeta se pondrá en verde y podrás elegirlo."))
        if state.chosenClients.contains("antigravity") {
            screen.add(Design.caption("El instalador no activa Antigravity ni añade el proyecto por ti; te indicará la carpeta para agregarla manualmente."))
        }
        screen.buttons.addArrangedSubview(quiet("Atrás") { [weak self] in
            guard let self = self else { return }
            let fromScreenTwo = self.state.recoverFromGit || self.state.spaceChoice == "existing"
            self.show(fromScreenTwo ? self.welcome() : self.state.cloud ? self.cloud() : self.mode())
        })
        screen.buttons.addArrangedSubview(next)
        return screen
    }

    /// Screen 6 · how much the chosen client may do on its own.
    func permissions() -> Screen {
        let screen = Screen(symbol: "lock.shield", tint: .systemGreen, title: "Dale permisos a Second Brain",
                            lede: "Second Brain trabaja de forma autónoma con tu ordenador: cuantos más permisos le des, mejor podrá trabajar. Pase lo que pase, nunca publica, envía ni paga nada que no hayáis acordado.", step: 5, total: total)
        let cards = OptionCards()
        let antigravityOnly = state.chosenClients == ["antigravity"]
        if antigravityOnly {
            screen.add(Design.caption("Antigravity mantiene sus permisos propios. Configura la confirmación y las acciones permitidas dentro de Antigravity."))
        } else {
            cards.add(to: screen.content, symbol: "hand.raised.fill", title: "Pregunta antes de actuar", detail: "Te pide confirmación en cada paso. Más lento, pero lo supervisas todo.", selected: state.profile == .askFirst)
            cards.add(to: screen.content, symbol: "bolt.fill", title: "Control total · recomendado", detail: "Opera el ordenador, instala, navega y usa Chrome sin pedir confirmación.", selected: state.profile != .askFirst)
            screen.retained.append(cards)
            if state.chosenClients.contains("antigravity") {
                screen.add(Design.caption("Esta selección se aplica a Codex o Claude Code. Antigravity mantiene sus propios permisos, que se configuran dentro de ese cliente."))
            }
        }
        screen.add(Design.caption(antigravityOnly
            ? "El instalador no cambia los permisos de Antigravity."
            : "Podrás cambiarlo más adelante desde los ajustes de tu cliente."))
        screen.buttons.addArrangedSubview(quiet("Atrás") { [weak self] in
            guard let self = self else { return }
            if !antigravityOnly { self.state.profile = cards.selected == 0 ? .askFirst : .neverAsk }
            self.show(self.environment())
        })
        screen.buttons.addArrangedSubview(primary("Continuar") { [weak self] in
            guard let self = self else { return }
            if !antigravityOnly { self.state.profile = cards.selected == 0 ? .askFirst : .neverAsk }
            self.show(self.macPermissions())
        })
        return screen
    }

    /// Reads a Mac privacy permission for the chosen clients from the system TCC database.
    /// Returns nil when macOS does not let this app read it (the usual case without Full Disk Access).
    func macPermission(_ service: String) -> Bool? {
        let bundles = state.chosenClients.compactMap { client -> String? in
            switch client {
            case "claude": return "com.anthropic.claudefordesktop"
            case "codex": return "com.openai.codex"
            default: return nil
            }
        }
        guard !bundles.isEmpty else { return nil }
        let process = Process(); process.executableURL = URL(fileURLWithPath: "/usr/bin/sqlite3")
        let list = bundles.map { "'" + $0 + "'" }.joined(separator: ",")
        process.arguments = ["/Library/Application Support/com.apple.TCC/TCC.db", "select client from access where service='\(service)' and auth_value=2 and client in (\(list))"]
        let out = Pipe(), err = Pipe(); process.standardOutput = out; process.standardError = err
        guard (try? process.run()) != nil else { return nil }
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { return nil }
        let granted = Set((String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? "").split(separator: "\n").map(String.init))
        return bundles.allSatisfy { granted.contains($0) }
    }
    /// Claude in Chrome: present when some Chrome profile has an extension whose manifest is named «Claude».
    static func claudeInChromeInstalled() -> Bool {
        let base = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Google/Chrome")
        guard let profiles = try? FileManager.default.contentsOfDirectory(atPath: base.path) else { return false }
        for profile in profiles {
            let extensions = base.appendingPathComponent(profile).appendingPathComponent("Extensions")
            guard let ids = try? FileManager.default.contentsOfDirectory(atPath: extensions.path) else { continue }
            for id in ids {
                let folder = extensions.appendingPathComponent(id)
                guard let versions = try? FileManager.default.contentsOfDirectory(atPath: folder.path) else { continue }
                for version in versions {
                    if let text = try? String(contentsOf: folder.appendingPathComponent(version).appendingPathComponent("manifest.json"), encoding: .utf8),
                       text.range(of: "\"name\"\\s*:\\s*\"Claude\"", options: .regularExpression) != nil { return true }
                }
            }
        }
        return false
    }

    /// Screen 7 · Mac privacy permissions, one card each: open the setting, check, or mark as done.
    func macPermissions() -> Screen {
        let screen = Screen(symbol: "macwindow.badge.plus", tint: .systemOrange, title: "Permisos del Mac",
                            lede: state.chosenClients.contains("antigravity")
                                ? "Puedes revisar estos permisos del Mac ahora o más tarde. Antigravity tiene sus propios controles y el instalador no puede comprobarlos ni cambiarlos."
                                : "Para que Second Brain pueda controlar el ordenador, ver la pantalla y leer tus archivos, macOS te pide activar tu cliente en estos ajustes. Puedes hacerlo ahora o más tarde.", step: 6, total: total)
        var specs: [(String, String, String, String, String, String)] = [
            ("accessibility", "cursorarrow.click.2", "Controlar el Mac", "Accesibilidad", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility", "kTCCServiceAccessibility"),
            ("screen", "rectangle.dashed.badge.record", "Ver la pantalla", "Grabación de pantalla", "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture", "kTCCServiceScreenCapture"),
            ("disk", "internaldrive", "Leer archivos", "Acceso total al disco", "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles", "kTCCServiceSystemPolicyAllFiles"),
            ("chrome", "globe", "Usar Chrome", "Extensión Claude en Chrome", "https://claude.com/chrome", "")]
        if state.chosenClients.contains("antigravity") && !state.chosenClients.contains("claude") {
            specs.removeAll { $0.0 == "chrome" }
        }
        var cards: [String: ConnectCard] = [:]
        var opens: [String: NSButton] = [:], checks: [String: NSButton] = [:], dones: [String: NSButton] = [:]
        let next = primary("Continuar") { [weak self] in self?.startPreparing() }
        func paint() {
            for (id, _, _, _, _, _) in specs {
                let on = state.macGranted.contains(id)
                cards[id]?.set(on ? .done : .pending, on ? "Activado." : "")
                opens[id]?.isHidden = on; checks[id]?.isHidden = on; dones[id]?.isHidden = true
            }
            next.isEnabled = specs.allSatisfy { state.macGranted.contains($0.0) }
        }
        func check(_ id: String, _ service: String) {
            let result: Bool? = id == "chrome" ? OnboardingController.claudeInChromeInstalled() : macPermission(service)
            if result == true { state.macGranted.insert(id); paint(); return }
            if result == false { state.macGranted.remove(id); paint(); cards[id]?.set(.problem, "Todavía no está activado para tu cliente. Abre el ajuste, actívalo y vuelve a comprobar."); return }
            let onlyAntigravity = !state.chosenClients.contains("codex") && !state.chosenClients.contains("claude")
            cards[id]?.set(.problem, onlyAntigravity
                ? "El instalador no puede comprobar los permisos de Antigravity. Revísalos en Antigravity y pulsa «Ya está»."
                : "macOS no deja comprobarlo desde aquí. Si ya lo has activado en el ajuste, pulsa «Ya está».")
            dones[id]?.isHidden = false
        }
        for (id, symbol, title, detail, url, service) in specs {
            let card = ConnectCard(symbol: symbol, title: title, detail: detail)
            let open = secondary(id == "chrome" ? "Instalar" : "Abrir ajuste", symbol: id == "chrome" ? "arrow.down.circle" : "gearshape") { NSWorkspace.shared.open(URL(string: url)!) }
            let verify = secondary("Comprobar", symbol: "arrow.clockwise") { check(id, service) }
            let done = secondary("Ya está", symbol: "checkmark") { [weak self] in self?.state.macGranted.insert(id); paint() }
            opens[id] = open; checks[id] = verify; dones[id] = done
            let row = NSStackView(views: [open, verify, done]); row.spacing = 8
            card.addTrailing(row)
            cards[id] = card; screen.add(card)
        }
        paint()
        screen.add(Design.caption(state.chosenClients.contains("antigravity")
            ? "En Antigravity, revisa los permisos y añade este espacio como proyecto manualmente. El instalador no puede comprobar ni cambiar esos ajustes."
            : "Lo que no actives ahora se te pedirá cuando Second Brain lo necesite."))
        screen.buttons.addArrangedSubview(quiet("Atrás") { [weak self] in self?.show(self!.permissions()) })
        screen.buttons.addArrangedSubview(quiet("Hacer más tarde") { [weak self] in self?.startPreparing() })
        screen.buttons.addArrangedSubview(next)
        return screen
    }

    // MARK: Screen 6 · prepare everything
    func prepare(preview: Bool = false) -> Screen {
        let screen = Screen(symbol: "sparkles", tint: .systemPurple, title: "Preparando tu espacio",
                            lede: "Instrucciones recibidas. Estoy configurando todo…", step: 7, total: total)
        let steps: [(String, String)] = [("base", "Creando tu base de conocimiento")] + (state.spaceChoice == "migrate" ? [("migrate", "Trayendo tu memoria de 4.3.1")] : []) + (state.cloud ? [("cloud", "Configurando ecosistema en la nube")] : [])
            + [("clients", "Instalando el entorno de trabajo"), ("permissions", "Ajustando permisos")]
        let list = NSStackView(); list.orientation = .vertical; list.alignment = .leading; list.spacing = 12
        var icons: [String: NSImageView] = [:]
        for (id, title) in steps {
            let icon = Design.symbol("circle", size: 20, color: .tertiaryLabelColor); icon.widthAnchor.constraint(equalToConstant: 26).isActive = true
            let label = Design.body(title, size: 15)
            let row = NSStackView(views: [icon, label]); row.spacing = 12; row.alignment = .centerY
            list.addArrangedSubview(row); icons[id] = icon
        }
        screen.add(list)
        let detail = Design.caption(""); detail.isHidden = true
        screen.add(detail)
        func mark(_ id: String, _ symbol: String, _ color: NSColor) {
            icons[id]?.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)?.withSymbolConfiguration(.init(pointSize: 20, weight: .medium))
            icons[id]?.contentTintColor = color
        }
        func begin(_ id: String) { mark(id, "circle.dotted", Design.accent) }
        func done(_ id: String) { mark(id, "checkmark.circle.fill", .systemGreen) }
        func note(_ text: String) { detail.stringValue = text; detail.isHidden = text.isEmpty }
        if preview {
            done("base"); if state.cloud { done("cloud") }; begin("clients")
            preparing = false
            return screen
        }
        let root = state.instance ?? (testRoot.map { URL(fileURLWithPath: $0) } ?? state.parentFolder.appendingPathComponent(state.spaceName))
        let vault = state.cloud ? originalsFolder : nil
        let authority = "La persona eligió «En varios equipos» en el instalador, conectó su cuenta de GitHub y creó el repositorio desde el instalador."
        func fail(_ id: String, _ text: String) {
            self.preparing = false
            mark(id, "xmark.circle.fill", .systemRed)
            screen.say("No he podido terminar: " + Runtime.plain(text) + " Tu información sigue conservada; puedes volver atrás y reintentar.")
            screen.buttons.addArrangedSubview(quiet("Atrás") { [weak self] in self?.show(self!.macPermissions()) })
        }
        func explainGit(_ text: String) -> String {
            let message = Runtime.plain(text)
            if message.contains("otra instancia") { return "Ese repositorio ya guarda otro espacio. Para continuarlo, usa «Ya tengo un espacio › En la nube»; para empezar de cero, crea un repositorio vacío nuevo." }
            if message.contains("archivos ajenos") || message.contains("vacío y dedicado") { return "El repositorio no está vacío (tiene README u otros archivos). Crea uno vacío, sin README, e inténtalo de nuevo." }
            if message.contains("Git no pudo") { return "GitHub no deja guardar desde este Mac todavía: inicia sesión en GitHub Desktop o revisa el enlace. Mientras tanto todo se guarda aquí y se publicará solo en cuanto pueda. Detalle: " + message }
            return "GitHub aún no responde; se publicará solo en cuanto pueda. Detalle: " + message
        }
        func setup() {
            begin("clients")
            Runtime.run(["--root", root.path, "setup", "--client", state.clients, "--profile", state.profile.rawValue]) { [weak self] ok, text in
                guard let self = self else { return }
                guard ok else { fail("clients", text); return }
                self.state.instance = root
                done("clients"); begin("permissions")
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { done("permissions"); self.preparing = false; self.show(self.ready()) }
            }
        }
        func connect() {
            guard state.cloud, !state.gitRepository.isEmpty, !state.recoverFromGit else { setup(); return }
            begin("cloud")
            let data: [String: Any] = ["provider": "git", "location": withLogin(state.gitRepository), "branch": "main", "authorization": authority]
            Runtime.run(["--root", root.path, "call", "sync", "configure"], input: try? JSONSerialization.data(withJSONObject: data)) { ok, text in
                guard ok else { fail("cloud", text); return }
                Runtime.run(["--root", root.path, "sync"]) { ok, text in
                    if ok, let result = Runtime.json(text), result["verified"] as? Bool == true { done("cloud") }
                    else { done("cloud"); note(explainGit(ok ? ((Runtime.json(text)?["error"] as? String) ?? text) : text)) }
                    setup()
                }
            }
        }
        func migrate(then proceed: @escaping () -> Void) {
            guard self.state.spaceChoice == "migrate", let legacy = self.state.legacyRoot, !self.state.migrationDone else { proceed(); return }
            begin("migrate")
            // Local: APFS copy-on-write clones (no shared inode with 4.3.1, no extra space). Cloud: originals stay
            // in 4.3.1 until an explicit `migrate --only-originals --originals copy` with the Dropbox store.
            let originals = self.state.cloud ? "skip" : "clone"
            Runtime.run(["--root", root.path, "migrate", "--from", legacy.path, "--originals", originals]) { ok, text in
                guard ok, let result = Runtime.json(text), let summary = result["summary"] as? [String: Any] else { fail("migrate", text); return }
                let n = { (key: String) -> Int in (summary[key] as? Int) ?? 0 }
                var lines = ["\(n("notes")) notas, \(n("sources")) fuentes, \(n("jobs")) encargos y \(n("capabilities")) capacidades traídas de 4.3.1."]
                if n("originals_pending") > 0 {
                    lines.append(self.state.cloud ? "\(n("originals_pending")) archivos pesados se quedan por ahora en tu Second Brain 4.3.1; no están en Dropbox todavía (ver Migración en la documentación)."
                                                  : "\(n("originals_pending")) archivos pesados no se pudieron traer; siguen en tu Second Brain 4.3.1 (ver migracion/informe.md en el espacio).")
                }
                if result["complete"] as? Bool != true { lines.append("La migración terminó con avisos: revisa migracion/informe.md en el espacio.") }
                if result["source_untouched"] as? Bool == false { lines.append("Aviso: algo escribió en la bóveda 4.3.1 durante la migración (¿un chat abierto?); la migración no la modificó.") }
                self.state.migrationSummary = lines.joined(separator: " ")
                self.state.migrationDone = true
                done("migrate"); proceed()
            }
        }
        if state.instance != nil {
            done("base"); migrate { connect() }
        } else if state.recoverFromGit {
            begin("base"); begin("cloud")
            var args = ["--root", root.path, "restore", "--provider", "git", "--location", withLogin(state.gitRepository), "--branch", "main", "--authorization", "La persona eligió «En la nube» en el instalador y comprobó este repositorio."]
            if let vault = vault { args += ["--vault", vault.path] }
            Runtime.run(args) { ok, text in
                guard ok else { fail("cloud", explainGit(text)); return }
                self.state.instance = root
                let result = Runtime.json(text)
                done("base"); done("cloud")
                var notes: [String] = []
                if let pending = result?["pending_objects"] as? Int, pending > 0 { notes.append("\(pending) archivos pesados llegarán cuando Dropbox los copie; el texto ya está disponible.") }
                if result?["complete"] as? Bool != true, let recovery = result?["recovery"] as? [String: Any], let error = recovery["error"] as? String { notes.append(explainGit(error)) }
                note(notes.joined(separator: " "))
                setup()
            }
        } else {
            begin("base")
            var args = ["--root", root.path, "init"]
            if let vault = vault { args += ["--vault", vault.path] }
            Runtime.run(args) { ok, text in
                guard ok else { fail("base", text); return }
                self.state.instance = root
                done("base")
                migrate { connect() }
            }
        }
        return screen
    }

    // MARK: Screen 9 · ready
    /// A space recovered from another Mac or reopened here already has its profile: no welcome, just open.
    var isNewSpace: Bool { state.spaceChoice == "create" }
    func ready() -> Screen {
        let clientName = OnboardingController.clients(for: state.clients).map(OnboardingController.clientName).joined(separator: " o ")
        let antigravityNote = OnboardingController.clients(for: state.clients).contains("antigravity")
            ? " En Antigravity, añade este espacio como proyecto antes de empezar."
            : ""
        let migrated = state.spaceChoice == "migrate"
        let second = isNewSpace ? "Empieza presentándote a tu Second Brain" : migrated ? "Tu memoria de 4.3.1 ya está aquí" : "Tu espacio ya está en este Mac"
        let lede = isNewSpace ? "Abre \(clientName) y escribe «Bienvenida» para empezar la conversación con tu second brain.\(antigravityNote)"
                 : migrated ? (state.migrationSummary.isEmpty ? "" : state.migrationSummary + " ") + "Abre \(clientName) y continúa donde lo dejaste. Tu Second Brain 4.3.1 no se ha modificado; si lo sigues usando, lo que cambies allí no se refleja aquí.\(antigravityNote)"
                            : "Abre \(clientName) y continúa donde lo dejaste.\(antigravityNote)"
        let screen = Screen(symbol: nil, title: "Todo listo.\n" + second, lede: lede, step: 0, total: total, centered: true)
        let text = NSMutableAttributedString(string: screen.titleLabel.stringValue)
        let paragraph = NSMutableParagraphStyle(); paragraph.alignment = .center; paragraph.lineSpacing = 4
        text.addAttributes([.font: NSFont.systemFont(ofSize: 36, weight: .bold), .foregroundColor: NSColor.labelColor, .paragraphStyle: paragraph], range: NSRange(location: 0, length: text.length))
        if let range = screen.titleLabel.stringValue.range(of: second) { text.addAttribute(.foregroundColor, value: Design.accent, range: NSRange(range, in: screen.titleLabel.stringValue)) }
        screen.titleLabel.attributedStringValue = text
        screen.ledeLabel.preferredMaxLayoutWidth = Design.contentWidth - 60
        let clients = OnboardingController.clients(for: state.clients)
        for (index, client) in clients.enumerated() {
            let title = "Abrir en \(OnboardingController.clientName(client))"
            let action: () -> Void = { [weak self] in self?.open(client) }
            if index == clients.count - 1 {
                screen.buttons.addArrangedSubview(primary(title, action))
            } else {
                screen.buttons.addArrangedSubview(secondary(title, symbol: nil, action))
            }
        }
        return screen
    }

    func open(_ client: String) {
        guard let root = state.instance else { return }
        if client == "antigravity" {
            guard let appURL = OnboardingController.antigravityApp() else {
                let alert = NSAlert(); alert.messageText = "No encuentro Antigravity en este Mac."
                alert.informativeText = "Instala Antigravity desde antigravity.google/download; tu espacio ya está preparado en \(root.path)."
                alert.runModal(); return
            }
            let opened = NSWorkspace.shared.open(appURL)
            let isGeminiHost = Bundle(url: appURL)?.bundleIdentifier == OnboardingController.antigravityBundleID
            let continuation = isNewSpace ? "Escribe «Bienvenida» para empezar." : "Continúa donde lo dejaste."
            let alert = NSAlert(); alert.messageText = opened ? "Abre el espacio en Antigravity" : "No se pudo abrir Antigravity"
            alert.informativeText = opened
                ? (isGeminiHost ? "En Gemini, entra en Antigravity y añade esta carpeta como proyecto:\n\(root.path)\n\n\(continuation)"
                               : "En Antigravity, añade esta carpeta como proyecto:\n\(root.path)\n\n\(continuation)")
                : "Abre Antigravity y añade esta carpeta como proyecto:\n\(root.path)"
            alert.runModal(); return
        }
        let bundle = client == "claude" ? "com.anthropic.claudefordesktop" : "com.openai.codex"
        guard let appURL = NSWorkspace.shared.urlForApplication(withBundleIdentifier: bundle) else {
            let alert = NSAlert(); alert.messageText = "No encuentro \(client == "claude" ? "Claude Code" : "Codex") en este Mac."
            alert.informativeText = "Instálalo desde su web oficial y vuelve a abrir Second Brain; tu espacio ya está preparado en \(root.path)."; alert.runModal(); return
        }
        var target = root
        if client == "claude" {
            var link = URLComponents(); link.scheme = "claude"; link.host = "code"; link.path = "/new"
            link.queryItems = [URLQueryItem(name: "folder", value: root.path)] + (isNewSpace ? [URLQueryItem(name: "q", value: "Bienvenida")] : [])
            if let url = link.url { target = url }
        }
        NSWorkspace.shared.open([target], withApplicationAt: appURL, configuration: NSWorkspace.OpenConfiguration()) { _, _ in }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}
