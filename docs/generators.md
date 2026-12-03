# Python figure generators

For complex plots use type: python and generator.script instead of datasets.
The project YAML optionally sets generators.root (default generators, relative
to the project YAML). Generator inputs are named files relative to data.root;
dependencies are files relative to generators.root. All are fingerprinted.
Only run trusted scripts: --trust-python-generators is required even for
validate. This is arbitrary Python execution, not a sandbox.

Implement generate(fig, ax, *, inputs, parameters, style). The engine owns
figure creation, global rcParams, initial axes, export and provenance.
Global style.yaml defaults and figure-level overrides are applied first.
The generator receives a private copy of the merged style and can override
artists, color cycles, axes, figure size and legend locally. A legend created
by the generator is preserved; otherwise the engine creates one using the
configured defaults. Use explicit artist kwargs or ax.set_prop_cycle for
custom palettes; no dedicated YAML profile is required. Existing named
profiles remain supported for compatibility. Do not create a new figure,
save, close, or show in generators. Export settings remain engine-owned.
The function is called once per render or validation.

## ENC example

Copy examples/generators/chapter_02 into integration/generators/.
Optionally merge shared defaults from enc_style.yaml into integration/style.yaml.
Merge the single figure from enc_figure.yaml into your existing registry.
Remove any old enc_shaping style_profile reference; the custom palette is now
in the generator itself. Replace the IV filename with
the actual selected measurement. Confirm length and cable mapping against
the original analysis. This single-sensor example reads the selected IV
file directly, rather than rerunning the all-sensor collection; the original
mapping and newest-file selection must be performed separately. No measured
data are included. The source formulae are extracted from the supplied script.

    thesis-tools --config integration/project.yaml --trust-python-generators validate --id images_chapter_02_ENC_vs_peaking_shaping_voltage_4stages
    thesis-tools --config integration/project.yaml --trust-python-generators render --id images_chapter_02_ENC_vs_peaking_shaping_voltage_4stages

The example uses plain Matplotlib rather than mplhep ATLAS style. Set shared
rcParams in style.yaml. The provided cosmetics are a starting approximation.

## Two-module ENC components at 90 ns

Use enc_components_figure.yaml and chapter_02/enc_components_90ns.py with the shared enc_model.py. Supply the actual selected short and long module names, sensor lengths, cable lengths and IV files. Unlike the four-stage figure, this source uses the final IV row for the baseline at fluence 1e13. The plotted current component is full parallel noise, not leakage-only shot noise. Defaults are the original script's 20–10000 ns, 300 samples and 90 ns reference; adjust to the actual original invocation if needed. No automatic selection is performed. The palette is local to the generator and all other common cosmetics inherit the shared style.
