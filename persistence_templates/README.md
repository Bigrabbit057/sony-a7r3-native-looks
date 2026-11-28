# Scoped startup helpers

These five ARM ELF templates and matching assembly sources are reused from the
Creative Studio project's `assets/templates/persist-*` helpers. They contain
synthetic `before`/`after` placeholders, not a distributed copy of Sony's startup
script. `persistence.startup_bundle()` fills those fields from the **same camera's
verified original** and binds write helpers to a fresh temporary permit token.

The only supported source is a 1283-byte `/usr/bin/startBTCore.sh` with SHA-256:

`33c82447cdbcdbd27e476ddf15f39f19a96d826d775e241d14ee0691d97beb27`

The six forward steps first comment out two selected lines, stage the known
bridge invocation, and activate it last. The inverse steps remove it in reverse
order. The helpers verify the whole expected file, ext2, file identity, length,
single link, bounded write and readback. The full `/usr` backup is read twice and
checked through a narrow read-only ext2 parser. These checks do **not** establish
independent recovery if the camera fails to boot.

`legacy-hashes.json` contains only hashes and lengths of two immutable historical
Recipe Lab bundles: `legacy-v1` and `resource-v2`. No AWB learner, old recipe, or
old runtime executable is shipped here. Every executable file must match one
complete profile; mixed files and custom-name Creative Studio variants are
refused. These are known historical profiles, not a claim about what is
currently installed on any connected camera. No camera is accessed on import.

## Integration

- `full_backup(t, camera, folder, progress, read_staged_file)` returns verified
  original startup bytes and filesystem metadata. The caller records same-device
  identity/fingerprint and retains the backup before any persistent edit.
- `startup_bundle(original)` builds 13 scoped helper payloads (six forward, six
  reverse, one read-only precheck). Save the bundle and original in that same
  device's private journal before executing.
- `edit_startup(t, bundle, reverse=False)` installs the hook; `reverse=True`
  removes that exact hook. It never writes a partition block directly. A failed
  forward edit attempts rollback only from an exact recognized intermediate
  state. A failed reverse does not report success or delete recovery helpers.
- `inspect_legacy(t)` is read-only. `migrate_legacy_bridge(t, profile, new_bridge)`
  disables only the exact known enable marker, waits for the original two
  processes to exit, checks their exit records, then replaces the exact bridge.
  It never kills a process, deletes old runtime files, or re-enables AWB.
- `replace_bridge(t, expected, replacement)` is an internal primitive for the
  install transaction. Callers must validate the replacement as their own fixed
  bundle and manage rollback; never expose its arguments as arbitrary UI input.

Terminal methods are supplied by `camera_io.Terminal`; the staged-file reader
has signature `(camera, remote_path, expected_size) -> (body, frame)`. All writes
remain under the caller's explicit install/uninstall transaction and device
preconditions. The module does not enable anything automatically.

Unit tests exercise synthetic originals and an in-memory transport. They are
offline checks, not a new-camera installation or cold-start acceptance test.
