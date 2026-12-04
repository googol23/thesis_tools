# Shared scientific libraries

Optionally add to project.yaml:

    library:
      root: library

The path is relative to project.yaml. Generators and extractors can import
helpers from that directory. Declare each dependency as library:filename.py
in the corresponding dependencies list; legacy script-root-relative paths
remain supported. Both are fingerprinted in the existing provenance.
The script directory is searched first for backward compatibility. Remove
or archive duplicate local helper copies when migrating to the library,
otherwise those copies can shadow the canonical model.

Example migration: copy examples/generators/chapter_02/enc_model.py and
examples/extractors/chapter_02/iv_helpers.py into integration/library.
Change their respective dependencies entries to library:enc_model.py and
library:iv_helpers.py. The Python import statements do not change.

The common loader temporarily displaces modules with local Python module
or regular package names and restores the previous import environment
even on errors. It supports sequential execution, not concurrent rendering,
namespace packages or a security sandbox. Only execute trusted scripts.
