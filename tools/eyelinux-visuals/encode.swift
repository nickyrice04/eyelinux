// Encode an offline sample on macOS with the stock SDK. No audio tracks.
import AVFoundation
import Foundation
import ImageIO

let argv = CommandLine.arguments
let input = URL(fileURLWithPath: argv[1])
let output = URL(fileURLWithPath: argv[2])
let count = Int(argv[3])!
let still = URL(fileURLWithPath: argv[4])
let temp = input.deletingLastPathComponent().appendingPathComponent("body.mp4")
let width = 960, height = 600, fps: Int32 = 12
let step = CMTime(value: 1, timescale: fps)
enum Failure: Error { case input, output, timedOut, decode(Int), mismatch }
let source = CGImageSourceCreateWithURL(input as CFURL, nil)
guard let source, CGImageSourceGetCount(source) == count else { throw Failure.input }
let settings: [String: Any] = [
    AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: width, AVVideoHeightKey: height,
    AVVideoColorPropertiesKey: [
        AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
        AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2,
        AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2
    ],
    AVVideoCompressionPropertiesKey: [
        AVVideoAverageBitRateKey: 1_400_000, AVVideoExpectedSourceFrameRateKey: Int(fps),
        AVVideoMaxKeyFrameIntervalKey: count, AVVideoAllowFrameReorderingKey: false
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

@MainActor func encode() async throws {
    let writer = try AVAssetWriter(outputURL: temp, fileType: .mp4)
    let sink = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
    let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: sink, sourcePixelBufferAttributes: [
        kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA,
        kCVPixelBufferWidthKey as String: width, kCVPixelBufferHeightKey as String: height
    ])
    try start(writer,sink)
    for i in 0..<(count-1) {
        try await waitFor(sink,writer)
        try autoreleasepool {
            var frame: CVPixelBuffer?
            guard let pool = adaptor.pixelBufferPool,
                  CVPixelBufferPoolCreatePixelBuffer(nil,pool,&frame) == kCVReturnSuccess,
                  let frame, let image = CGImageSourceCreateImageAtIndex(source,i,nil) else { throw Failure.input }
            CVPixelBufferLockBaseAddress(frame,[])
            let bitmap = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
            let context = CGContext(data: CVPixelBufferGetBaseAddress(frame),width:width,height:height,
                                    bitsPerComponent:8,bytesPerRow:CVPixelBufferGetBytesPerRow(frame),
                                    space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:bitmap)
            context?.draw(image,in:CGRect(x:0,y:0,width:width,height:height))
            CVPixelBufferUnlockBaseAddress(frame,[])
            guard context != nil, adaptor.append(frame,withPresentationTime:CMTime(value:Int64(i),timescale:fps))
            else { throw writer.error ?? Failure.output }
        }
    }
    try await finish(writer,sink,count-1)
}

func openTrack(_ file: URL, decoded: Bool) async throws -> (AVAssetReader,AVAssetReaderTrackOutput) {
    let asset = AVURLAsset(url:file)
    guard let track = try await asset.loadTracks(withMediaType:.video).first else { throw Failure.decode(#line) }
    let reader = try AVAssetReader(asset:asset)
    let attrs = [kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA]
    let trackOut = AVAssetReaderTrackOutput(track:track,outputSettings:decoded ? attrs : nil)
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

// Reuse the actual first compressed sample for a bit-exact loop closure.
func closeLoop() async throws {
    let (reader,source) = try await openTrack(temp,decoded:false)
    guard let head = nextFrame(source), let format = head.formatDescription else { throw Failure.decode(#line) }
    let writer = try AVAssetWriter(outputURL:output,fileType:.mp4)
    let sink = AVAssetWriterInput(mediaType:.video,outputSettings:nil,sourceFormatHint:format)
    try start(writer,sink)
    for i in 0..<count {
        try await waitFor(sink,writer)
        guard let sample = (i==0 || i==count-1) ? head : nextFrame(source) else { throw Failure.decode(#line) }
        let t = CMTime(value:Int64(i),timescale:fps)
        var timing = CMSampleTimingInfo(duration:step,presentationTimeStamp:t,decodeTimeStamp:.invalid)
        var copy: CMSampleBuffer?
        guard CMSampleBufferCreateCopyWithNewTiming(allocator:nil,sampleBuffer:sample,sampleTimingEntryCount:1,
            sampleTimingArray:&timing,sampleBufferOut:&copy)==noErr, let copy, sink.append(copy)
        else { throw writer.error ?? Failure.output }
    }
    guard nextFrame(source)==nil, reader.status == .completed else { throw Failure.decode(#line) }
    try await finish(writer,sink,count)
}

func rgb(_ buffer: CVPixelBuffer) throws -> Data {
    CVPixelBufferLockBaseAddress(buffer,.readOnly)
    defer { CVPixelBufferUnlockBaseAddress(buffer,.readOnly) }
    guard CVPixelBufferGetWidth(buffer)==width, CVPixelBufferGetHeight(buffer)==height,
          let bytes = CVPixelBufferGetBaseAddress(buffer)?.assumingMemoryBound(to:UInt8.self)
    else { throw Failure.decode(#line) }
    var out = [UInt8]()
    out.reserveCapacity(width*height*3)
    for y in 0..<height {
        let start = y*CVPixelBufferGetBytesPerRow(buffer)
        for x in 0..<width {
            let i = start + x*4
            out.append(bytes[i+2])
            out.append(bytes[i+1])
            out.append(bytes[i])
        }
    }
    return Data(out)
}

func verify() async throws {
    let (reader,source) = try await openTrack(output,decoded:true)
    var first = Data(), moving = false
    for i in 0..<count {
        guard let sample = nextFrame(source), let frame = sample.imageBuffer else { throw Failure.decode(#line) }
        if i==0 { first = try rgb(frame) }
        if !moving && i>0 { moving = try rgb(frame) != first }
        if i==count-1, try rgb(frame) != first { throw Failure.mismatch }
    }
    guard moving, nextFrame(source)==nil, reader.status == .completed else { throw Failure.decode(#line) }
    try first.write(to:still)
}

do {
    try await encode()
    try await closeLoop()
    try await verify()
} catch {
    fputs("Local H.264 encoder failed (\(error))\n",stderr)
    exit(1)
}
