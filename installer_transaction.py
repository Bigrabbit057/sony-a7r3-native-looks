"""Transport-injected RAM/settings executor; never discovers or opens a camera.

IO: capture()->complete first_install_plan snapshot; read(domain,address,size),
write(domain,address,before,after); guard(); sync_settings(); record(event,data).
Every phase boundary checks the full state; every write checks exact preimage
and readback and calls guard. Property phases synchronize before and after.

Set io.uncertain (or io.native.uncertain/io.ui.uncertain), rollback_allowed=False,
or raise OutcomeUncertain to prohibit automatic rollback after ambiguous I/O.
No persistence/boot files are touched here. Receipts only cover this transaction,
not instruction visibility, rendered photographs or cold-start verification.
Journal record() must durably save intent before returning; an unavailable
journal stops writes, including rollback writes.
"""
from dataclasses import dataclass
import hashlib
import json

import first_install_plan as first


class TransactionError(RuntimeError):
    pass


class OutcomeUncertain(TransactionError):
    """Adapter cannot safely permit further writes, even if bytes seem familiar."""


def _require(ok, message):
    if not ok:
        raise TransactionError(message)


def _allow_write(io):
    for obj in (io, getattr(io, 'native', None), getattr(io, 'ui', None)):
        if obj is None:
            continue
        _require(not getattr(obj, 'uncertain', False), 'adapter reports uncertain outcome; writes prohibited')
        allowed = getattr(obj, 'rollback_allowed', True)
        if callable(allowed):
            allowed = allowed()
        _require(allowed is not False, 'adapter prohibits further writes/rollback')


def _guard(io):
    _allow_write(io)
    _require(io.guard() is not False, 'live context guard rejected transaction')


def _checkpoint(plan, io, index):
    _guard(io)
    snapshot = io.capture()
    check_snapshot(plan, snapshot, index, io.record)
    _guard(io)
    return snapshot


def check_snapshot(plan, snapshot, index, record, message='complete phase state differs from expected prefix'):
    """Validate the supplied capture and journal its differences, without I/O.

    Workflow final checks must use the same evidence path as phase checks.
    In particular, never re-read a failed capture to diagnose an earlier state.
    """
    try:
        _require(plan.classify(snapshot) == index, message)
    except BaseException:
        # Diagnose the rejected capture itself, never a later re-read that may
        # already have changed. A failed private journal must not mask the
        # original classification error or authorize another write.
        try:
            expected = plan.states[index].as_dict()
            differences = []

            def describe(value, present):
                if not present:
                    return {'present': False}
                raw = value if isinstance(value, bytes) else json.dumps(
                    value, sort_keys=True, separators=(',', ':')).encode('utf-8')
                return dict(present=True, type=type(value).__name__,
                            bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())

            def compare(want, got, group):
                for key in sorted(set(want) | set(got)):
                    if key not in want or key not in got or want[key] != got[key]:
                        differences.append(dict(group=group,
                            key=f'0x{key:08x}' if group == 'settings' else key,
                            expected=describe(want.get(key), key in want),
                            actual=describe(got.get(key), key in got)))

            compare({k: v for k, v in expected.items() if k not in ('regions', 'settings')},
                    {k: v for k, v in snapshot.items() if k not in ('regions', 'settings')}, 'fields')
            compare(expected['regions'], snapshot['regions'], 'regions')
            compare(expected['settings'], snapshot['settings'], 'settings')
            record('checkpoint_mismatch', dict(index=index, message=message, differences=differences))
        except BaseException:
            pass
        raise
    return snapshot


def _event(io, event, **details):
    io.record(event, details)


def _exchange(plan, io, index, forward, progress=None):
    step = plan.steps[index]
    before, after = (step.before, step.after) if forward else (step.after, step.before)
    _guard(io)
    _require(io.read(step.domain, step.address, len(before)) == before, 'exact write preimage changed')
    details = dict(index=index, phase=step.phase, forward=forward, domain=step.domain,
                   address=step.address, before_hex=before.hex(), after_hex=after.hex())
    _event(io, 'write_intent', **details)
    _guard(io)
    # Recheck after durable journaling/guard: neither operation is assumed atomic.
    _require(io.read(step.domain, step.address, len(before)) == before, 'preimage changed after intent')
    if progress is not None:
        progress['write_attempts'] += 1
    result = io.write(step.domain, step.address, before, after)
    if result is False or (isinstance(result, dict) and result.get('uncertain')):
        raise OutcomeUncertain('writer returned an uncertain result')
    _allow_write(io)
    _require(io.read(step.domain, step.address, len(after)) == after, 'write readback differs')
    _guard(io)
    _event(io, 'write_verified', **details)


def _sync(io, phase, forward, edge):
    _guard(io)
    _event(io, 'settings_sync_intent', phase=phase, forward=forward, edge=edge)
    io.sync_settings()
    _guard(io)
    _event(io, 'settings_sync_verified', phase=phase, forward=forward, edge=edge)


def _run_forward(plan, io, progress):
    _checkpoint(plan, io, 0)
    index = 0
    while index < len(plan.steps):
        phase = plan.steps[index].phase
        _checkpoint(plan, io, index)
        _event(io, 'phase_start', phase=phase, index=index, forward=True)
        if phase == 'slot-settings':
            _sync(io, phase, True, 'before')
            _checkpoint(plan, io, index)
        while index < len(plan.steps) and plan.steps[index].phase == phase:
            _exchange(plan, io, index, True, progress)
            index += 1
        if phase == 'slot-settings':
            _sync(io, phase, True, 'after')
        _checkpoint(plan, io, index)
        _event(io, 'phase_verified', phase=phase, index=index, forward=True)
    _checkpoint(plan, io, len(plan.steps))


def _run_restore(plan, io, index):
    _checkpoint(plan, io, index)
    while index:
        phase = plan.steps[index - 1].phase
        _checkpoint(plan, io, index)
        _event(io, 'phase_start', phase=phase, index=index, forward=False)
        if phase == 'slot-settings':
            _sync(io, phase, False, 'before')
            _checkpoint(plan, io, index)
        while index and plan.steps[index - 1].phase == phase:
            _exchange(plan, io, index - 1, False)
            index -= 1
        if phase == 'slot-settings':
            _sync(io, phase, False, 'after')
        _checkpoint(plan, io, index)
        _event(io, 'phase_verified', phase=phase, index=index, forward=False)
    _checkpoint(plan, io, 0)


def _receipt(status, *, ok=False, applied=False, restored=False, needs_recovery=False, error=None):
    return dict(status=status, ok=ok, applied=applied, restored=restored,
                needs_recovery=needs_recovery, error=error,
                startup_installed=False, cold_boot_verified=False,
                instruction_visibility_verified=False, photo_verified=False)


def _quiet_event(io, event, receipt):
    try:
        io.record(event, dict(receipt))
    except BaseException:
        receipt['receipt_journal_saved'] = False
    else:
        receipt['receipt_journal_saved'] = True
    return receipt


def execute(plan, io):
    """Apply from exact prefix zero; known-prefix failure rolls back, otherwise stop.

Returns a receipt instead of hiding recovery results inside an exception. An
adapter-raised OutcomeUncertain forbids further writes for this call even if it
forgot to set its persistent uncertain flag. The caller must preserve the plan,
original snapshot and journal when needs_recovery is true.
"""
    progress = dict(write_attempts=0)
    try:
        plan.validate()
        _run_forward(plan, io, progress)
        _event(io, 'ram_settings_applied', steps=len(plan.steps))
        return _quiet_event(io, 'transaction_receipt', _receipt('applied', ok=True, applied=True))
    except BaseException as exc:
        error = f'{type(exc).__name__}: {exc}'
        if isinstance(exc, OutcomeUncertain):
            return _quiet_event(io, 'transaction_receipt', _receipt('needs-recovery', needs_recovery=True, error=error))
        if not progress['write_attempts']:
            # A rejected initial preimage is not permission to undo someone
            # else's existing installation merely because it matches our target.
            try:
                _allow_write(io)
            except BaseException:
                result = _receipt('needs-recovery', needs_recovery=True, error=error)
            else:
                result = _receipt('rejected-before-write', error=error)
            return _quiet_event(io, 'transaction_receipt', result)
        try:
            _guard(io)
            # Only a new COMPLETE capture can authorize reverse replay.
            index = plan.classify(io.capture())
            _event(io, 'rollback_begin', prefix=index, original_error=error)
            _run_restore(plan, io, index)
            result = _receipt('restored-after-error', restored=True, error=error)
        except BaseException as recovery:
            result = _receipt('needs-recovery', needs_recovery=True,
                              error=error + '; recovery stopped: ' + f'{type(recovery).__name__}: {recovery}')
        return _quiet_event(io, 'transaction_receipt', result)


def restore(plan, io):
    """Explicit reverse replay of any exact known prefix on the bound body/boot."""
    try:
        plan.validate()
        _guard(io)
        index = plan.classify(io.capture())
        _event(io, 'restore_begin', prefix=index)
        _run_restore(plan, io, index)
        result = _receipt('restored', ok=True, restored=True)
    except BaseException as exc:
        result = _receipt('needs-recovery', needs_recovery=True, error=f'{type(exc).__name__}: {exc}')
    return _quiet_event(io, 'transaction_receipt', result)


@dataclass(frozen=True)
class RestorePlan:
    """Existing plan re-bound to a freshly verified current context for uninstall.

Native/UI target must still equal the installed fixed target. Current settings
outside the original slot1/2 property set are pinned and preserved. This is not
an authorization to restore boot scripts/files, whose own journal is separate.
"""
    saved: object
    context: first.FrozenSnapshot
    states: tuple

    @property
    def steps(self):
        return self.saved.steps

    def validate(self):
        self.saved.validate()
        expected = _rebound_states(self.saved, self.context)
        _require(self.states == expected, 'rebound restore plan was modified')
        return first.load_manifest()

    def classify(self, snapshot):
        manifest = self.validate()
        now = first._freeze(snapshot, manifest['regions'])
        try:
            return self.states.index(now)
        except ValueError as exc:
            raise TransactionError('uninstall context or exact prefix differs') from exc


def _rebound_states(saved, context):
    original, target = saved.states[0], saved.states[-1]
    _require(context.identity == original.identity and context.fingerprint == original.fingerprint,
             'uninstall belongs to another body')
    _require(context.regions == target.regions, 'installed memory does not equal saved target')
    current_settings = dict(context.settings)
    _require(all(current_settings[k] == v for k, v in first.SLOT_TARGET.items()), 'installed slot settings were changed')
    result = []
    for state in saved.states:
        values = dict(current_settings)
        old_values = dict(state.settings)
        for key in first.SLOT_TARGET:
            values[key] = old_values[key]
        result.append(first.FrozenSnapshot(context.identity, context.fingerprint, context.boot_id,
                                          state.regions, tuple(sorted(values.items())), context.scene, context.style))
    _require(result[-1] == context, 'rebound target differs')
    return tuple(result)


def rebind_for_restore(saved_plan, current_snapshot, repeat_snapshot):
    """Prepare uninstall on the same body after a new boot/settings change.

Require two equal current captures, photo M/Standard/sRGB/PPoff, and exact
installed RAM/slot settings. Preserve current WB, exposure and all non-slot
properties. Neither old boot context nor old unrelated properties are restored.
"""
    manifest = saved_plan.validate()
    # First-install Plan.validate returns the manifest; be explicit if a caller
    # passes an unsupported custom plan type.
    _require(type(saved_plan) is first.Plan, 'requires the saved original first-install plan')
    a, b = (first._freeze(s, manifest['regions']) for s in (current_snapshot, repeat_snapshot))
    _require(a == b, 'uninstall captures changed')
    return RestorePlan(saved_plan, a, _rebound_states(saved_plan, a))
