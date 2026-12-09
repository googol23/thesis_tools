# Portable figure filenames

The default scope includes images referenced by any scanned TeX file, including
inactive chapters. Use --scope all to include unreferenced images and gallery
files. Only basenames are renamed; directories and image contents are unchanged.
Names use lowercase ASCII letters, digits, underscores and hyphens, with a
single dot before the lowercase extension. Accents are transliterated where
possible; other characters become separators or are dropped. Collisions receive
a deterministic suffix; existing files are not overwritten.

```bash
thesis-tools --config integration/project.yaml rename-figures > rename_plan.json
jq '{rename_count, renames, tex_changes, unresolved}' rename_plan.json
thesis-tools --config integration/project.yaml rename-figures --plan rename_plan.json --apply > rename_result.json
```

For all images, specify --scope all on both commands. Apply requires an unchanged
reviewed plan, including file hashes. Unresolved references block apply unless
--allow-unresolved is explicitly supplied after review. Literal includegraphics
arguments are rewritten to explicit thesis-root-relative paths with extensions;
comments, captions, labels and other text remain unchanged. The static inventory
does not expand macros, custom commands, verbatim environments or conditional
TeX. Review these manually and compile before publishing. The command checks
reference resolution after applying and attempts rollback on failure. Use a
clean Git checkpoint and do not edit the project concurrently. Hard links must
be supported on the local filesystem.

Figure IDs and the local figure registry are not changed. The plan reports
affected IDs: manually synchronize original_image and output paths if needed,
including any other configuration paths referring to old names. Generated
artifacts are not renamed. Commit the image and TeX changes together in the
Overleaf clone after reviewing git diff and compiling.
