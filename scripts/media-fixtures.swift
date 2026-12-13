// Synthetic test inputs. No user documents or voice are included.
import AppKit
import PDFKit
import Foundation
let destination = URL(fileURLWithPath: CommandLine.arguments[1])
try FileManager.default.createDirectory(at: destination, withIntermediateDirectories: true)
let image = NSImage(size: NSSize(width: 1000, height: 300))
image.lockFocus()
NSColor.white.setFill(); NSRect(x: 0, y: 0, width: 1000, height: 300).fill()
NSString(string: "La motivación aparece al actuar.").draw(at: NSPoint(x: 40, y: 140), withAttributes: [.font: NSFont.systemFont(ofSize: 42), .foregroundColor: NSColor.black])
image.unlockFocus()
let rep = NSBitmapImageRep(data: image.tiffRepresentation!)!
try rep.representation(using: .png, properties: [:])!.write(to: destination.appendingPathComponent("motivation.png"))
let pdf = PDFDocument(); pdf.insert(PDFPage(image: image)!, at: 0)
pdf.write(to: destination.appendingPathComponent("motivation.pdf"))
