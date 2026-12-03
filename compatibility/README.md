# R461 compatibility repair

The public R460 runtime is preserved byte for byte, including the embedded 1.3.7 model support, CARLOTTA bundle reuse and the indoor companion limit. Only its compatibility worker and API baseline are updated, in both production and diagnostic loaders.

Game build **27116065** changed the live model loading graph. The `LoadHero` coroutine calls a wrapper that invokes one combined male/female equipment loader; that function ends with a stack-restoring terminal jump to the weapon loader. R460 required three globally unique, directly called loaders and stopped with `Ambiguous semantic anchor male`.

R461 requires the same live caller, owner, complete signatures and all three model-directory anchors. It accepts the previous direct graph or the verified combined graph. Multiple live roots, competing gender paths, missing weapon paths and unsupported jumps still fail validation. It does not select the first candidate or hard-code current native addresses.

Three type aliases introduced by later R460 code were absent from the original API baseline. `type_aliases461.json` relates those names to their original baseline types. The correspondence was checked against archived R460 interop metadata using the complete property layout/type graph and enum constants. Current layouts, required property uniqueness, native names and compiled API references remain validated.

Validation: production and diagnostic workers passed against the current installed game, each resolving 111 names and validating 252 compiled references and 75 game type references. The unchanged embedded support module's seven game references also passed. Ten regression tests cover old/new call graphs and ambiguous/invalid cases; twelve updater regression tests passed.

The archived previous-game test directory contained mismatched native metadata and was correctly rejected; it is not evidence of a successful previous-game native test. Backward call-graph behavior is covered by the regression fixtures. No game was started and no in-game rendering or FPS measurement is claimed.

Run regression tests with `COMPAT_ENGINE` pointing to an extracted compatibility engine, then `python tests/test_compatibility461.py`. The engine supplies the existing metadata parser and vendor module. `release_tools/patch_compatibility461.py` updates a verified extracted R460 installer using the existing resource embedding tool. Original game binaries and model data must not be committed.
