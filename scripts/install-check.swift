import Foundation

@main enum Check {
    static func main() {
        do {
            guard CommandLine.arguments.count == 3 else { throw InstallError.invalid("Expected resources and test support paths") }
            let result = try RuntimeInstall.install(resources: URL(fileURLWithPath: CommandLine.arguments[1]), support: URL(fileURLWithPath: CommandLine.arguments[2]))
            print(result.path)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(2)
        }
    }
}
