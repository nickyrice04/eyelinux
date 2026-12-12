// SPDX-License-Identifier: MIT
// Offline 1080p preview on macOS using the stock SDK. Plymouth uses the PNGs.
// Keep the last pose visible briefly at the end of a standalone screening.
import AVFoundation
import Foundation
import ImageIO

let argv = CommandLine.arguments
guard argv.count == 3 else {
    fputs("Usage: swift film.swift PREVIEW_OR_FRAME_DIRECTORY NEW_OUTPUT.mp4\n", stderr)
    exit(2)
}
let input = URL(fileURLWithPath: argv[1], isDirectory: true)
let output = URL(fileURLWithPath: argv[2])
let width = 1920, height = 1080, fps: Int32 = 25
enum Failure: Error { case input, output, timedOut, decode(Int), mismatch }
// Passing a preview build lets the screening continue through the zoom.
// A directory of boot frames alone still works for the earlier films.
let theme = input.appendingPathComponent("usr/share/plymouth/themes/eyelinux")
let boot = FileManager.default.fileExists(atPath: theme.path) ? theme : input
let session = input.appendingPathComponent("session")
let bootCount = try FileManager.default.contentsOfDirectory(atPath: boot.path)
    .filter { $0.hasPrefix("frame-") && $0.hasSuffix(".png") }.count
// Focus and First Light both have 201 boot frames. Focus needs a full
// session sequence even though its last picture is completely black.
let descriptor = try? String(contentsOf: boot.appendingPathComponent("eyelinux.plymouth"), encoding: .utf8)
let focus = descriptor?.split(whereSeparator: \.isNewline).contains("Description=Focus") == true
guard [126, 156, 181, 201, 216].contains(bootCount), !focus || bootCount == 201 else { throw Failure.input }
let frames = bootCount + (focus || bootCount == 181 ? 40 : 0)
for i in bootCount..<frames {
    guard FileManager.default.fileExists(atPath: session.appendingPathComponent("frame-\(i).png").path)
    else { throw Failure.input }
}
let count = frames + (focus ? 10 : frames == 126 ? 20 : 25)
let referenceIndex = focus ? bootCount-1 : frames-1
guard !FileManager.default.fileExists(atPath: output.path) else { throw Failure.output }
let settings: [String: Any] = [
    AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: width, AVVideoHeightKey: height,
    AVVideoColorPropertiesKey: [
        AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
        AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2,
        AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2
    ],
    AVVideoCompressionPropertiesKey: [
        AVVideoAverageBitRateKey: 8_000_000, AVVideoExpectedSourceFrameRateKey: Int(fps),
        AVVideoMaxKeyFrameIntervalKey: Int(fps), AVVideoAllowFrameReorderingKey: false
    ]
]

func waitFor(_ sink: AVAssetWriterInput, _ writer: AVAssetWriter) async throws {
    let deadline = Date().addingTimeInterval(10)
    while !sink.isReadyForMoreMediaData {
        guard writer.status == .writing, Date() < deadline else { throw Failure.timedOut }
        try await Task.sleep(nanoseconds: 2_000_000)
    }
}

func start(_ writer: AVAssetWriter, _ sink: AVAssetWriterInput) throws {
    guard writer.canAdd(sink) else { throw writer.error ?? Failure.output }
    writer.add(sink)
    guard writer.startWriting() else { throw writer.error ?? Failure.output }
    writer.startSession(atSourceTime: .zero)
}

func finish(_ writer: AVAssetWriter, _ sink: AVAssetWriterInput, _ frames: Int) async throws {
    writer.endSession(atSourceTime: CMTime(value: Int64(frames),timescale:fps))
    sink.markAsFinished()
    await writer.finishWriting()
    guard writer.status == .completed else { throw writer.error ?? Failure.output }
}

// Compare across the whole composition. The optical center may be dark.
// Both the source and decoder buffers are BGRA, with a variable row stride.
func luma(_ frame: CVPixelBuffer) throws -> [Int] {
    guard CVPixelBufferGetPixelFormatType(frame) == kCVPixelFormatType_32BGRA,
          CVPixelBufferLockBaseAddress(frame, .readOnly) == kCVReturnSuccess else { throw Failure.input }
    defer { CVPixelBufferUnlockBaseAddress(frame, .readOnly) }
    guard let bytes = CVPixelBufferGetBaseAddress(frame)?.assumingMemoryBound(to: UInt8.self)
        else { throw Failure.input }
    var result = [Int]()
    for y in stride(from: 4, to: height, by: 8) {
        let row = bytes + y * CVPixelBufferGetBytesPerRow(frame)
        for x in stride(from: 4, to: width, by: 8) {
            let p = row + x * 4
            result.append((19 * Int(p[0]) + 183 * Int(p[1]) + 54 * Int(p[2])) >> 8)
        }
    }
    return result
}

@MainActor func encode() async throws -> [Int] {
    let writer = try AVAssetWriter(outputURL: output, fileType: .mp4)
    let sink = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
    let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: sink, sourcePixelBufferAttributes: [
        kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA,
        kCVPixelBufferWidthKey as String: width, kCVPixelBufferHeightKey as String: height
    ])
    try start(writer,sink)
    var hold = [Int]()
    for i in 0..<count {
        try await waitFor(sink,writer)
        try autoreleasepool {
            var frame: CVPixelBuffer?
            let name = "frame-\(min(i,frames-1)).png"
            let file = (i < bootCount || frames == bootCount ? boot : session).appendingPathComponent(name)
            guard let source = CGImageSourceCreateWithURL(file as CFURL, nil),
                  let pool = adaptor.pixelBufferPool,
                  CVPixelBufferPoolCreatePixelBuffer(nil,pool,&frame) == kCVReturnSuccess,
                  let frame, let image = CGImageSourceCreateImageAtIndex(source,0,nil),
                  image.width == width, image.height == height else { throw Failure.input }
            CVPixelBufferLockBaseAddress(frame,[])
            let bitmap = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
            let context = CGContext(data: CVPixelBufferGetBaseAddress(frame),width:width,height:height,
                                    bitsPerComponent:8,bytesPerRow:CVPixelBufferGetBytesPerRow(frame),
                                    space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:bitmap)
            context?.draw(image,in:CGRect(x:0,y:0,width:width,height:height))
            CVPixelBufferUnlockBaseAddress(frame,[])
            if i == referenceIndex {
                hold = try luma(frame)
                guard hold.filter({ $0 > 40 }).count > 100 else { throw Failure.mismatch }
            }
            if focus && i == frames-1 {
                guard try luma(frame).allSatisfy({ $0 == 0 }) else { throw Failure.mismatch }
            }
            guard context != nil, adaptor.append(frame,withPresentationTime:CMTime(value:Int64(i),timescale:fps))
            else { throw writer.error ?? Failure.output }
        }
    }
    try await finish(writer,sink,count)
    return hold
}

func openTrack(_ file: URL) async throws -> (AVAssetReader,AVAssetReaderTrackOutput) {
    let asset = AVURLAsset(url:file)
    let tracks = try await asset.loadTracks(withMediaType: .video)
    guard tracks.count == 1, let track = tracks.first,
          try await asset.loadTracks(withMediaType: .audio).isEmpty,
          try await track.load(.naturalSize) == CGSize(width: width, height: height),
          try await track.load(.nominalFrameRate) == Float(fps) else { throw Failure.decode(#line) }
    let reader = try AVAssetReader(asset:asset)
    let attrs = [kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA]
    let trackOut = AVAssetReaderTrackOutput(track:track,outputSettings:attrs)
    reader.add(trackOut)
    guard reader.startReading() else { throw Failure.decode(#line) }
    return (reader,trackOut)
}

// AVAssetReader also emits empty timing markers at edit boundaries.
func nextFrame(_ source: AVAssetReaderTrackOutput) -> CMSampleBuffer? {
    while let buffer = source.copyNextSampleBuffer() {
        if buffer.numSamples > 0 { return buffer }
    }
    return nil
}

func verify(hold: [Int]) async throws {
    let (reader,source) = try await openTrack(output)
    for i in 0..<count {
        let time = CMTime(value: Int64(i), timescale: fps)
        guard let sample = nextFrame(source), let frame = sample.imageBuffer,
              sample.presentationTimeStamp == time, CVPixelBufferGetWidth(frame) == width,
              CVPixelBufferGetHeight(frame) == height else { throw Failure.decode(#line) }
        if i == 0 || (focus && i >= frames-1) {
            guard try luma(frame).allSatisfy({ $0 < 8 }) else { throw Failure.mismatch }
        } else if i == (focus ? referenceIndex : count-1) {
            // Allow modest H.264 losses while rejecting a missing or unrelated frame.
            let decoded = try luma(frame)
            var error = 0, signal = 0
            for (a,b) in zip(decoded, hold) {
                error += (a-b)*(a-b)
                signal += b*b
            }
            guard decoded.count == hold.count, 25 * error < signal else { throw Failure.mismatch }
        }
    }
    guard nextFrame(source)==nil, reader.status == .completed else { throw Failure.decode(#line) }
    print("Verified \(count) silent frames at \(width) × \(height), \(fps) fps.")
}

do {
    let hold = try await encode()
    try await verify(hold: hold)
} catch {
    fputs("Local H.264 encoder failed (\(error))\n",stderr)
    exit(1)
}
