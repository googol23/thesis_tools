# Reference line, box and text overlays

Add overlays at figure level, alongside axes and datasets. They are
independent of dataset extraction, fits, statistics and categorical colors.

```yaml
axes:
  aspect: equal
overlays:
  - type: line
    slope: 1
    intercept: 0
    label: Equality
    style:
      color: black
      linestyle: '--'
      linewidth: 1.5
  - type: vline
    x: 1200
  - type: hline
    y: 1200
  - type: segment
    start: [800, 900]
    end: [1500, 1800]
```

All coordinates are in data units. The first three line types extend
across the visible axes; segments have finite endpoints. For arbitrary
angles on linear axes, slope = tan(angle in radians). Use vline for a
vertical line. A slope/intercept line requires linear axes; hline, vline
and segment also support log axes subject to valid data coordinates.
Equal aspect uses equal data-unit scaling, preserving axis limits by
default (adjustable: box); a square figure alone is not sufficient.

The default line/box style is black dashed, linewidth 1.5. Style supports color,
linestyle, linewidth, alpha, zorder, marker and markersize. A label adds
the overlay to the automatically generated legend; omit it to hide the
entry. Existing custom generator legends are not rebuilt. For custom
generators overlays target the primary axes passed to the generator.

Overlays do not extend the data-derived or explicitly configured limits,
advance the color cycle, or affect statistics. Out-of-view overlays are
clipped. Configuration is recorded in the existing figure provenance.
No Python trust flag is required for overlays themselves.


## Box (rectangular region)

Use a box overlay to outline a region in data coordinates. The two
opposite corners can be specified in either order; both width and height
must be nonzero.

```yaml
overlays:
  - type: box
    start: [128, 500]
    end: [256, 1500]
    label: Region of interest
    style:
      color: black
      linestyle: '--'
      linewidth: 1.5
      alpha: 0.9
      zorder: 5
```

The box is a single closed, unfilled line with the same style on all four
sides. It has at most one legend entry and uses the existing overlay style
keys and defaults. Coordinates are in data units, not normalized axes or
figure coordinates. On logarithmic axes, the corresponding coordinates
must be strictly positive. Boxes are clipped to the axes and do not
change limits, autoscaling, statistics or the categorical color cycle.


## Text annotations

Use type: text to position a string directly on an axes in data coordinates.
The x and y values identify the **center of the text bounding box** by
default. Rotation is in degrees in the displayed plot, counterclockwise
for positive values, with zero (horizontal text) as the default. Rotation
is about the alignment anchor, not scaled by the data-unit aspect ratio.

```yaml
overlays:
  - type: text
    text: "Full depletion"
    x: 65
    y: 2400
    rotation: 90
    style:
      color: black
      fontsize: 12
```

Text inherits the current font family and weight unless explicitly overridden.
The font size is independent of rcParams.font.size and defaults to 12 points.
Set the shared default in style.yaml:

```yaml
overlay_styles:
  text:
    fontsize: 12
```

A positive finite numeric size is required for this default. To override
all text overlays in one figure, use the same mapping under its style.
Multipanel and generator profiles can supply their own defaults; explicit
figure style and then panel style take precedence. An individual overlay's
style.fontsize wins over all these defaults. Remove local fontsize fields
to inherit the shared value. Font sizes are in physical points, not data
units or pixels. Rescaling exported figures in LaTeX can still change
their apparent size on the page. Image annotation styles are unaffected.

It defaults to black, zorder 3 and centered horizontal, vertical and
multiline alignment. Style supports color, alpha, zorder, fontsize,
fontweight, fontstyle, fontfamily, horizontalalignment (ha),
verticalalignment (va), multialignment and bbox (optional Matplotlib
text-box style mapping). Set the alignment explicitly to anchor to
another part of the text; rotation still uses that anchor. Do not mix
short and long alignment names. The text field is the displayed
annotation, not a legend label; text overlays never add legend entries.

Coordinates and angles must be finite numbers. On logarithmic axes,
the corresponding data coordinate must be positive. Text is clipped
to the axes, does not alter limits or consume palette colors, and
works with standard plots, custom generator overlays, and multipanel
panels (including inherited panel_defaults.overlays). Configuration is
recorded in render provenance. For direct Python, pass the same
overlay mapping to draw_figure or draw_overlays. Both accept the shared
style mapping through the style keyword.
