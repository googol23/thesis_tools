# Python figure generators

For complex plots use type: python and generator.script instead of datasets.
The project YAML optionally sets generators.root (default generators, relative
to the project YAML). Generator inputs are named files relative to data.root;
dependencies are files relative to generators.root. All are fingerprinted.
Only run trusted scripts: --trust-python-generators is required even for
validate. This is arbitrary Python execution, not a sandbox.

Implement generate(fig, ax, *, inputs, parameters, style). The engine owns
figure creation, global rcParams, final axes and legend, export and provenance.
Do not create a new figure, call style.use, save, close, or show in generators.
Use the named style profile for artist cosmetics. Figure-level overrides
remain possible. The function is called once per render or validation.

## ENC example

Copy examples/generators/chapter_02 into integration/generators/.
Merge enc_style.yaml into integration/style.yaml and the single figure from
enc_figure.yaml into your existing registry. Replace the IV filename with
the actual selected measurement. Confirm length and cable mapping against
the original analysis. This single-sensor example reads the selected IV
file directly, rather than rerunning the all-sensor collection; the original
mapping and newest-file selection must be performed separately. No measured
data are included. The source formulae are extracted from the supplied script.

    thesis-tools --config integration/project.yaml --trust-python-generators validate --id images_chapter_02_ENC_vs_peaking_shaping_voltage_4stages
    thesis-tools --config integration/project.yaml --trust-python-generators render --id images_chapter_02_ENC_vs_peaking_shaping_voltage_4stages

The example uses plain Matplotlib rather than mplhep ATLAS style. Set shared
rcParams in style.yaml. The provided cosmetics are a starting approximation.
