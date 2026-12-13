# Diagrams and pictures

Manually classify existing figures with type: diagram or type: picture.
Both behave identically; no datasets or Python scripts are applied.
Original images are read relative to the thesis root.
Without resize or annotations, the original bytes are copied into generated output.
For declarative masks, labels and callouts, see [image annotations](image-annotations.md).
Omit output to keep the original relative path, or explicitly specify a
path with the same extension. Replace the automatically generated .pdf
output for raster originals. Vector PDF, SVG and EPS are copied unchanged.

```yaml
figures:
  detector_photo:
    type: picture
    original_image: images/chapter_02/detector.jpg
    resize:
      target_dpi: 300
      width_mm: 120
```

DPI is a physical print density, not a pixel dimension. width_mm refers
to the intended printed width. If omitted, the source's embedded square
DPI determines the physical width; absent or inconsistent metadata
requires explicit width_mm. Aspect ratio is preserved (pixel rounding).
Resizing uses Lanczos; no upscaling unless allow_upscale: true.
If the original is too small, the actual effective DPI is recorded in
the sidecar instead of claiming the requested density was reached.
Upscaling does not recover detail. Some formats, including WebP, do not
reliably store DPI metadata. The effective DPI depends on the actual
LaTeX placement width. Resizing is raster-only; vector resize requests
are rejected. Animated/multi-frame raster resizing is not supported.
JPEG resizing entails re-encoding. Copy mode is byte-identical.
The original thesis is never modified. Existing type: static still means
skip. Use validate/render as usual; no Python trust flag is required.
