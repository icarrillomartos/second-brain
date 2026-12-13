import AppKit

@main enum Launcher {
    static func main() {
        let app = NSApplication.shared
        let delegate = OnboardingController()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
        withExtendedLifetime(delegate) {}
    }
}
