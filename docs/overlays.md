# Reference line overlays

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

The default style is black dashed, linewidth 1.5. Style supports color,
linestyle, linewidth, alpha, zorder, marker and markersize. A label adds
the overlay to the automatically generated legend; omit it to hide the
entry. Existing custom generator legends are not rebuilt. For custom
generators overlays target the primary axes passed to the generator.

Overlays do not extend the data-derived or explicitly configured limits,
advance the color cycle, or affect statistics. Out-of-view overlays are
clipped. Configuration is recorded in the existing figure provenance.
No Python trust flag is required for overlays themselves.
