# Central categorical palette

Add to the existing global style YAML (do not replace unrelated cosmetics):

```yaml
palette:
  semantic:
    n_side: 'tab:blue'
    p_side: 'tab:red'
  cycle:
    - '#009E73'
    - '#E69F00'
    - '#CC79A7'
    - '#56B4E9'
    - '#D55E00'
    - '#F0E442'
    - '#000000'
    - '#0072B2'
```

Replace the explicit color inside each dataset's style mapping with
color_role, preserving all other cosmetics:

```yaml
style:
  color_role: n_side
  linewidth: 2
```

Use p_side for the red p-side. Remove explicit scatter face/edge colors
if they would override the role; facecolors: none remains supported.
The legacy dataset-level color_role is still accepted. A nested role
takes precedence over the legacy key (including null to disable it).
The semantic key is removed before passing artist options to Matplotlib.
Explicit dataset color overrides the role; roles override inherited
generic colors. Inherited colors remain unchanged when no role is given.
Uncolored line, scatter, errorbar and 1D histogram datasets use the
general cycle in dataset order; fixed colors do not advance it. The cycle
restarts per figure and wraps after its last color. It does not attempt
perceptual collision detection; use markers and line patterns as well.
2D histograms and heatmaps keep their colormaps. Hollow scatter markers
retain transparent faces and receive the assigned edge color.

The palette cycle also sets axes.prop_cycle within the rendering context,
overriding an existing rcParams axes.prop_cycle when configured. Custom
Python generators can use their own explicit colors and receive the style
mapping; roles are automatically resolved only for standard datasets.
Gaussian fit lines inherit the actual histogram color unless explicitly
overridden. The per-dataset provenance records the role, color source and
resolved scalar color when available. Without a palette, existing plots
retain their prior styling; unknown roles fail at render time. No
automatic migration of existing figure definitions is performed.


## Data-aware assignment for nearby curves

Opt in per figure (the cycle is inherited from the shared style):

```yaml
style:
  palette:
    assignment: proximity
```

Or set palette.assignment: proximity once in the global style. The default,
assignment: cycle, retains the existing sequential behavior. Proximity
requires a nonempty palette.cycle. It applies to standard line and errorbar
datasets (central curves only), including the direct array API and each
multipanel panel independently. Scatter, histograms, heatmaps and custom
generators retain their existing coloring behavior.

For each pair of curves, the algorithm interpolates a sorted representation
on their common visible X interval (256 samples), without extrapolation.
Repeated X values are averaged for comparison only. Linear and log axes are
supported; other axis scales fall back to sequential assignment. Explicit
axis limits constrain comparison when supplied. Close curves are weighted
more strongly, with a soft separation scale of 4% of the visible Y range;
longer shared X intervals receive more weight. Error bars, marker geometry,
opacity, draw styles and the exact path of nonmonotone curves are not modeled.
No original data are changed.

Pairwise palette separation uses the minimum CIEDE2000 distance across
normal vision and full protanopia, deuteranopia and tritanopia simulations
(Machado et al., 2009). The algorithm improves the weighted sum of these
distances using deterministic swaps and replacements, up to 50 iterations.
It is a heuristic, not a guarantee of globally optimal or fully accessible
colors. Use redundant markers and line patterns for dense plots.

Explicit colors, inherited fixed artist colors and semantic roles remain
unchanged and contribute as fixed neighbors when they are curves. Only
automatic curve colors are reassigned; all palette entries are eligible.
Distinct colors are used for automatic curves when enough are available,
otherwise colors are reused evenly. Identical RGBA palette entries are
deduplicated for optimization. With no comparable overlapping curves the
ordinary cycle remains in effect. Dataset order, legend order and marker
styles remain unchanged. The per-dataset provenance records
color_source: proximity and the actual resolved color.

Because assignment depends on the other curves and axis limits, a module
may have different colors in different figures. Use explicit colors or
semantic roles when cross-figure identity is required.

References:
- Sharma, Wu & Dalal (2005), CIEDE2000 implementation notes,
  https://www.hajim.rochester.edu/ece/sites/gsharma/ciede2000/
- Machado, Oliveira & Fernandes (2009), A Physiologically-based Model
  for Simulation of Color Vision Deficiency, DOI: 10.1109/TVCG.2009.113.
