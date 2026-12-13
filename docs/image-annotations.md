# Declarative raster image annotations

Use the existing picture or diagram type with an annotations mapping.
No generator script, extractor, or Python trust flag is necessary.
The original file is never edited by rendering. Publication uses the
usual verified replacement workflow and archives the original.

Example:

    detector:
      type: picture
      original_image: images/gallery/detector.png
      output: images/chapter_02/detector.png
      annotations:
        coordinates: normalized
        background: {dim: 0.45, tint: 0.1, feather: 0.005}
        regions:
          - id: detector
            type: polygon
            points: [[0.1, 0.4], [0.8, 0.4], [0.9, 0.9], [0.1, 0.9]]
          - type: polyline
            points: [[0.6, 0.5], [0.7, 0.2], [0.8, 0.1]]
            width: 0.025
        items:
          - type: callout
            text: High voltage
            target: [0.7, 0.6]
            position: [0.8, 0.2]
          - type: text
            text: Data cable
            position: [0.5, 0.3]
            rotation: 30
            style: {color: white, fontsize: 12}

## Coordinates and masks

Normalized coordinates range from 0 to 1 independently in x and y.
Pixels use the original source dimensions (image edges 0..width and
0..height); after resizing they are transformed automatically.
Both modes use a top-left origin, x to the right, y downward.
Positive text rotation is counterclockwise in the displayed image.
Text is centered on position by default, with rotation about the anchor.

Regions are a union of foreground masks: rectangle and ellipse use
start/end opposite bounding corners; polygon uses points (at least
three); polyline uses points (at least two) and positive width.
Optional region IDs must be unique. Polyline width, feather and blur
use source pixels in pixels mode or a fraction of the shorter image
dimension in normalized mode. The same lengths scale with resizing.
Feather expands protection outward only, leaving mask interiors exact.

Background processing is applied outside the union: optional Gaussian
blur, then dim (black blend, 0..1), then tint (color blend, 0..1,
tint_color defaults to #64748b). Defaults are zero for all effects.
If there are no regions, an explicitly requested background effect
applies to the entire image. Mask outlines are not drawn automatically.

## Annotation items

- text: text, position, optional rotation in degrees, style.
- callout: same as text, plus target and optional style.arrowprops.
- marker: text (e.g. "1"), position, optional rotation, label and style.
- rectangle, ellipse, polygon: same geometry as regions, style and optional label.
- polyline: points, style.linewidth (points), optional label.

Text, callout and marker styles accept color, fontsize (points), fontweight,
fontstyle, fontfamily, ha, va, multialignment, rotation, alpha, zorder,
bbox. Bbox is a mapping of boxstyle, facecolor, edgecolor, linewidth,
linestyle, alpha, pad (or null). Arrowprops accepts arrowstyle, color,
linewidth, linestyle, alpha, mutation_scale, shrinkA, shrinkB,
connectionstyle. Outline styles accept color, linewidth, linestyle,
alpha, zorder and facecolor (none by default; polylines cannot be filled).
Items are clipped to the original canvas. Text cannot invoke external TeX.
Mathtext is supported.

For numbered component legends, set marker text to a quoted string
and label to the component description, then use legend.show: true.
Labels on other items are also supported. Entries are deduplicated.
Legend styles accept loc, fontsize, title, title_fontsize, frameon,
facecolor, edgecolor, framealpha, ncols, bbox_to_anchor and labelcolor.
Legend placement is within the image; no extra canvas is allocated.

## Central defaults

Use image_annotations in the shared style YAML (or figure.style.image_annotations)
to override coordinates, dpi, background, text, callout, marker, outline
and legend settings. Precedence: built-in defaults, global style,
figure style, annotations, item style (item.rotation wins).
Masks and items are always figure-local. No processing is enabled until
a figure has an explicit annotations mapping. Mapping values merge.
For example:

    image_annotations:
      dpi: 100
      callout:
        fontsize: 12
        bbox: {facecolor: white, edgecolor: black}
        arrowprops: {arrowstyle: "->", linewidth: 1.5}
      background:
        feather: 0.005

Annotation dpi converts point-sized cosmetics to pixels (default 100,
independent of embedded print DPI and plot export DPI). It does not
resample the image. Font and mathtext rcParams are inherited. Plot
figsize, layout and bbox_inches never change the image canvas.

## Export and provenance

Without resize, the original pixel dimensions are exact. With resize,
the existing Lanczos resize runs first and annotations are composited
at the resulting dimensions. The transparent Agg layer is composited
onto the Pillow image; pixels outside effects and strokes are not
resampled. RGB/RGBA PNG output preserves unmodified pixels exactly;
JPEG is necessarily re-encoded. Alpha is preserved during background
processing, and drawing can add opacity. Processed photos are converted
to RGB/RGBA. ICC and EXIF metadata and print DPI are retained where
supported. Normalize nonstandard EXIF orientation before annotating.
Vector and multi-frame sources are not supported for annotation;
lossless copy mode remains available for them. The file extension
must remain the same.

The render sidecar records the original fingerprint, figure definition,
global style, resolved annotations and input/output pixel dimensions.
Dry run validates schema, input dimensions and pixel bounds without
writing. Publication verifies the render manifest; annotations do not
qualify for the rename-only fast path. After archival, rerender against
the gallery original. Use replace-originals rather than copying over
the original directly if repeatable annotation is required.


## Hardware annotation style

The numbered-badge style supports repeated component numbers, bent leader
paths with endpoint dots, rounded outlines with a contrasting stroke,
and a separate legend panel. See configs/style.yaml for the centralized
hardware appearance and examples/annotations/fee_setup.yaml for a photo
definition that uses it. No generator script is needed.

    annotations:
      regions:
        - type: rectangle
          start: [0.2, 0.3]
          end: [0.6, 0.8]
          outline: true
      items:
        - type: badge
          text: "1"
          label: High voltage
          position: [0.7, 0.2]
          leaders:
            - [[0.7, 0.4], [0.55, 0.5]]
            - [[0.8, 0.4], [0.8, 0.6]]

A leader starts at the badge center automatically. Each path is a list of
one or more subsequent points. Repeat the same text and label on several
badges to make a single legend entry; conflicting labels are rejected.
Regions can specify outline: true to draw their outline as well as protect
the underlying pixels. Rectangles can use corner_radius (coordinate units)
or the shared outline.corner_radius (reference pixels). Region softness
is a Gaussian radius in coordinate units, for intentionally soft masks.
outline.stroke_color and stroke_width add a contrasting stroke behind the
outline; widths are points, as for outline.linewidth. A YAML dash pattern
such as [0, [5, 3]] is supported. A separate foreground_tint value optionally
tints the protected pixels, while tint still applies to the background.

Shared badge, leader and canvas settings are in image_annotations.
Badge radius, badge fontsize, leader widths, canvas margin/gap and external
legend width, padding, radius, border and separator widths are reference
pixels. Set reference_height (e.g. 773) to scale them with the final photo
height; omit it for absolute output pixels. Outline widths and the external
legend fontsize are points at annotation dpi, also scaled by reference_height.
Per-figure reference_size: [width, height] optionally defines the coordinate
reference for pixel-mode geometry and checks aspect ratio; coordinates scale
to the source or resized photo. It is not a shared style setting.

With legend.show: true and placement: right, labelled badges appear in a
separate legend to the right of the photo. The legend uses the same badge
style, frame, separators and one shared font size reduced if necessary.
Only labelled badges are supported in the right legend; use placement:
inside for the previous generic Matplotlib legend. External legend sizing is
controlled by legend.width, padding, radius, border_width, separator_width,
separator_color, fontweight, linespacing and the usual fontsize, facecolor,
edgecolor and labelcolor. Canvas background, margin and gap are independent
of figure/export layout. Output grows to accommodate the legend and margins;
the photo is not resized. Provenance records the true output_pixels and
photo_rect [left, top, width, height]. With explicit resize, width_mm records
the full canvas print width and photo_width_mm the intended photo width.
Without the right legend or margins the original canvas size is retained.
