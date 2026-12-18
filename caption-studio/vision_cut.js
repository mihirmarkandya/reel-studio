// Cuts people or the main object out of pictures with macOS's own Vision (nothing is downloaded or sent anywhere).
// osascript -l JavaScript vision_cut.js people|object a.jpg b.jpg …  →  writes a.jpg.png, b.jpg.png … (white = cut out)
ObjC.import('Vision'); ObjC.import('CoreImage'); ObjC.import('AppKit');
function run(argv) {
  const people = argv.shift() === 'people', ctx = $.CIContext.context, gray = $.CGColorSpaceCreateDeviceGray();
  for (const f of argv) {
    const h = $.VNImageRequestHandler.alloc.initWithURLOptions($.NSURL.fileURLWithPath(f), $({}));
    const r = people ? $.VNGeneratePersonSegmentationRequest.alloc.init : $.VNGenerateForegroundInstanceMaskRequest.alloc.init;
    if (people) { r.qualityLevel = 0; r.outputPixelFormat = 0x4C303038; } // most accurate, 8-bit
    const err = Ref();
    if (h.performRequestsError($([r]), err) && r.results.count) {
      const o = r.results.objectAtIndex(0);
      const buf = people ? o.pixelBuffer : o.generateScaledMaskForImageForInstancesFromRequestHandlerError(o.allInstances, h, err);
      const png = ctx.PNGRepresentationOfImageFormatColorSpaceOptions($.CIImage.imageWithCVPixelBuffer(buf), $.kCIFormatL8, gray, $({}));
      png.writeToFileAtomically(f + '.png', true);
    }
  }
}
