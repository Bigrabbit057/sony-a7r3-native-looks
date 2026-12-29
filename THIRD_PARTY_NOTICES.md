# Third-party notices

The application source is licensed GPL-3.0-only. File-level provenance and third-party licenses remain applicable.

## Look targets

The fixed CC/RVP fits use selected targets from `A7C2-Looks-and-DCP-3.0.3.zip`. Its MIT statements, original license and attribution are retained in `THIRD_PARTY_LICENSES/look-package-3.0.3/`. The fitted values and source hashes are recorded in `recipes/`.

The C3 menu extends these fixed targets with NC, GR Positive Film and GR Vivid from the same archive. The adapted matrix/grid/Gamma records, archive/member hashes and packed camera ordering are under `c3-menu/recipes/`. They are not official camera-manufacturer simulations. The user's private authored recipe and photographs are excluded.

The public USER COLOR example uses the CC matrix and grid with the GR Positive Film curve. The same upstream notices apply to these components.

## GOLD 200 V3 color data

The fitted color data in `c3-menu/recipes/gold200.json` and record 7 of `recipes.bin` are derived from [spektrafilm 0.3.4 by Andrea Volpato](https://github.com/andreavolpato/spektrafilm). Bigrabbit057 / Sony A7R III Native Looks contributors fitted the simulated film and print response to a matrix, grid and tone curve for this camera. The adapted data are shared under **CC BY-SA 4.0**. Keep the [original license](THIRD_PARTY_LICENSES/spektrafilm/SPEKTRAFILM_LICENSE.txt), [modification history](THIRD_PARTY_LICENSES/spektrafilm/CHANGELOG.txt) and credit with redistributions. No upstream profile files or simulator code are included.

## C3 imaging backend

`c3-menu/src/backend/` is a GPL-3.0 derivative of Kevin2651486613/a7r3-ram-extension-menu, commit `8f75bc120140f178d30312e22bb16bdc159db542`. Its license is retained in `THIRD_PARTY_LICENSES/a7r3-ram-extension-menu/LICENSE`. Changes include the seven-slot receiver, the Standard/PASM/PP gate, absolute matrix restoration and the existing C3 selection protocol. Boot and UI sources are published alongside this derivative. Complete firmware/configuration pin dumps are excluded; only metadata/hashes are public.

Offline source builds use pyelftools (public domain) and, for the optional loader, Keystone Engine (GPLv2). These Python packages and the GNU ARM compiler are developer-installed dependencies, not bundled binaries. Their licenses do not change the license of the project source.

The newer A7C II simulator used during research is separately licensed PolyForm Noncommercial 1.0.0 and is **not bundled**. See [acknowledgements](ACKNOWLEDGEMENTS.md) for the pinned version. No license on the simulator is silently reassigned to GPL here.

## Application lineage

The previous Sony A7R III Creative Studio application is GPL-3.0-only. Modules reused from it must retain source and attribution. Recipe Lab is GPLv3; its old recipe database and AWB follower are not part of this project's fixed CC/RVP product.

The bounded USB identity/session source in `transport_vendor/` uses ma1co's Sony-PMCA-RE under its MIT license. Its license and per-file provenance are included there; [DEPENDENCIES.md](DEPENDENCIES.md) records the local changes. The Windows UI preview excludes this adapter. Device-check and installer-acceptance builds include full notices for their actual runtime dependencies; those notices must be retained in any later release.

The SHA-1 implementation in `transport_vendor/pmca/usb/crypto.py` also identifies AJ Alt's python-sha1 as its source. Its complete MIT license and upstream attribution are retained in `THIRD_PARTY_LICENSES/python-sha1/`.

The separate development device-check build includes Python, PyUSB and pycryptodomex, with their complete installed-distribution licenses. It additionally retains the build-tool licenses for PyInstaller, its hooks and dependencies in `licenses/`. Its exact versions and bundled-source hashes are recorded in `BUILD_PROVENANCE.json`. Builds do not include a USB driver DLL or install drivers. The default device-check build keeps installation controls disabled; the separately named, explicitly selected installer-acceptance build enables the reviewed development workflow.

## Camera data excluded

Sony firmware, original memory snapshots, user settings backups, calibration arrays from other projects and photographs are not relicensed by this application. They are excluded from public source and binary packages. Hashes and source locations document expected compatibility; they are not permission to redistribute original firmware.
