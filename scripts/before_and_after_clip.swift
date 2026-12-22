// Makes one Before-and-after clip, H.264 with no sound at 60 frames a second: <this> <parts.json> <out.mp4>.
// Each part of the JSON's list says what it is of, and names each side's frames, a side left out being missing: one
// frame stands still; more are a motion, 120 a second, played at normal speed, then at quarter speed.
import AVFoundation
import AppKit

struct Part: Decodable {
  let says: String
  let before: [String]?
  let after: [String]?
}
let parts = try JSONDecoder().decode([Part].self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1])))
let out = URL(fileURLWithPath: CommandLine.arguments[2])
let framesASecond = 120.0, rate = 60.0

// Each side is 540 wide and as tall as an iPhone 15 Pro's page with the toolbar shown, under a heading and over a caption.
let pane = CGSize(width: 540, height: 986)
let gap = 24.0, heading = 96.0, footer = 72.0
let width = Int(pane.width * 2 + gap * 3), height = Int(heading + pane.height + footer) / 2 * 2

// What each frame of the clip shows: a part, which of its frames, and the caption.
struct Shown: Equatable {
  let part: Int
  let frame: Int
  let says: String
}
var shown: [Shown] = []
func hold(_ seconds: Double, _ part: Int, _ frame: Int, _ says: String) {
  shown += Array(repeating: Shown(part: part, frame: frame, says: says), count: Int(seconds * rate))
}
for (at, part) in parts.enumerated() {
  let last = max(part.before?.count ?? 0, part.after?.count ?? 0) - 1
  if last == 0 {
    hold(2, at, 0, part.says)
    continue
  }
  for (speed, said) in [(1.0, "normal speed"), (0.25, "quarter speed")] {
    let says = "\(part.says), \(said)"
    hold(0.5, at, 0, says)
    let count = Int((Double(last) / framesASecond / speed * rate).rounded(.up))
    shown += (0...count).map {
      Shown(part: at, frame: min(last, Int(Double($0) / rate * speed * framesASecond)), says: says)
    }
    hold(0.7, at, last, says)
  }
}

let writer = try AVAssetWriter(outputURL: out, fileType: .mp4)
writer.shouldOptimizeForNetworkUse = true  // so it can start playing before it has all arrived
let input = AVAssetWriterInput(mediaType: .video, outputSettings: [
  AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: width, AVVideoHeightKey: height,
  AVVideoColorPropertiesKey: [
    AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
    AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2,
    AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2,
  ],
  AVVideoCompressionPropertiesKey: [
    AVVideoAverageBitRateKey: 4_000_000, AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel,
  ],
])
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [
  kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
  kCVPixelBufferWidthKey as String: width, kCVPixelBufferHeightKey as String: height,
])
writer.add(input)
precondition(writer.startWriting(), "\(String(describing: writer.error))")
writer.startSession(atSourceTime: .zero)

func text(_ words: String, size: CGFloat, centre: CGFloat, base: CGFloat, most: CGFloat, grey: CGFloat = 1) {
  func line(_ size: CGFloat) -> NSAttributedString {
    NSAttributedString(string: words, attributes: [
      .font: NSFont.systemFont(ofSize: size, weight: .semibold), .foregroundColor: NSColor(white: grey, alpha: 1),
    ])
  }
  let fitting = line(min(size, size * most / line(size).size().width))
  fitting.draw(at: NSPoint(x: centre - fitting.size().width / 2, y: base))
}

func drawn(_ frame: Shown) -> CVPixelBuffer {
  var buffer: CVPixelBuffer?
  CVPixelBufferPoolCreatePixelBuffer(nil, adaptor.pixelBufferPool!, &buffer)
  CVPixelBufferLockBaseAddress(buffer!, [])
  defer { CVPixelBufferUnlockBaseAddress(buffer!, []) }
  let context = CGContext(
    data: CVPixelBufferGetBaseAddress(buffer!), width: width, height: height, bitsPerComponent: 8,
    bytesPerRow: CVPixelBufferGetBytesPerRow(buffer!), space: CGColorSpace(name: CGColorSpace.sRGB)!,
    bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)!
  context.interpolationQuality = .high
  context.setFillColor(CGColor(gray: 0.13, alpha: 1))
  context.fill(CGRect(x: 0, y: 0, width: width, height: height))
  NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
  let part = parts[frame.part]
  for (side, (name, files)) in [("Before", part.before), ("After", part.after)].enumerated() {
    let left = gap + Double(side) * (pane.width + gap), centre = left + pane.width / 2
    text(name, size: 52, centre: centre, base: footer + pane.height + 16, most: pane.width)
    guard let files else {
      text("Missing", size: 52, centre: centre, base: footer + pane.height / 2, most: pane.width, grey: 0.6)
      continue
    }
    // The shorter motion holds its last frame.
    let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: files[min(frame.frame, files.count - 1)]) as CFURL, nil)!
    let picture = CGImageSourceCreateImageAtIndex(source, 0, nil)!
    let scale = min(pane.width / Double(picture.width), pane.height / Double(picture.height))
    let size = CGSize(width: Double(picture.width) * scale, height: Double(picture.height) * scale)
    let corner = CGPoint(x: centre - size.width / 2, y: footer + pane.height - size.height)
    context.draw(picture, in: CGRect(origin: corner, size: size))
  }
  text(frame.says, size: 40, centre: CGFloat(width) / 2, base: 12, most: CGFloat(width) - gap * 2)
  return buffer!
}

var last: (Shown, CVPixelBuffer)?
for (at, frame) in shown.enumerated() {
  autoreleasepool {
    let picture = last?.0 == frame ? last!.1 : drawn(frame)
    last = (frame, picture)
    while !input.isReadyForMoreMediaData { usleep(2000) }
    precondition(adaptor.append(picture, withPresentationTime: CMTime(value: CMTimeValue(at), timescale: 60)))
  }
}
input.markAsFinished()
writer.endSession(atSourceTime: CMTime(value: CMTimeValue(shown.count), timescale: 60))
let done = DispatchSemaphore(value: 0)
writer.finishWriting { done.signal() }
done.wait()
precondition(writer.status == .completed, "\(String(describing: writer.error))")
