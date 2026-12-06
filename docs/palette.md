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

Set color_role: n_side or color_role: p_side on a dataset and remove its
explicit style.color (and explicit scatter face/edge colors if applicable).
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
