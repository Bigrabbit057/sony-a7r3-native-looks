"""Fixed first-install workflow with explicit injected camera session.

Not a public entry point yet: desktop writes stay disabled pending device
acceptance. Existing research/Recipe Lab installations are rejected here;
their migration must be separately recognized, never treated as factory.
"""
import hashlib

import first_install_plan as first
import installer_transaction as transaction
import persistence
import private_backup
import runtime_inputs
import runtime_package
import runtime_deployment
import color_sources
from support.packet import read_staged_file


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def _certain(io, receipt=None):
    """A failed child adapter must stop persistent writes too, not only RAM."""
    for adapter in (io, getattr(io, 'native', None), getattr(io, 'ui', None), getattr(io, 'color_sources', None)):
        if adapter is None:
            continue
        if getattr(adapter, 'uncertain', False):
            return False
        allowed = getattr(adapter, 'rollback_allowed', True)
        if callable(allowed):
            allowed = allowed()
        if allowed is False:
            return False
    return not receipt or (not receipt.get('needs_recovery')
                           and receipt.get('receipt_journal_saved', True) is not False)


def install_first(io, t, camera, path, progress, record):
    """Run only inside the same checked, exclusive Session as CaptureIO.

    Full backup and private original receipt precede any persistent modification.
    Installation completes only after RAM/settings, files and startup readback.
    New desktop/cold-boot/photographic acceptance is a separate result.
    """
    initial, repeat = io.capture(), io.capture()
    recipe = private_backup.recipes()
    plan = first.build_plan(initial, repeat, recipe)
    startup = t.read(persistence.SCRIPT)
    original, armed = persistence.original_script(startup)
    require(not armed and not t.exists(persistence.BRIDGE),
            'Existing startup installation requires separately verified migration')
    require(not t.exists(persistence.LEGACY_P), 'Existing Recipe Lab requires separate migration')
    native, ui = runtime_inputs.derive(initial['regions'], io.kernel_capture(), recipe)
    package = runtime_package.assemble(native, ui)
    io.set_ui_inputs(ui)
    bundle = persistence.startup_bundle(original)
    source_original = io.color_sources.read()
    color_sources.validate_original(source_original, initial['regions'])
    private_backup.save(path / 'installation-original.json', initial, startup, None, source_original)
    progress('正在保存并复核这台相机的完整系统分区备份…')
    backed_original, _ = persistence.full_backup(t, camera, path, progress, read_staged_file)
    require(backed_original == original, 'Startup changed during full backup')
    require(io.capture() == initial, 'Camera state changed during backup; installation not started')
    require(io.color_sources.read() == source_original, 'Color sources changed during backup; installation not started')
    record('installation_prepared', dict(steps=len(plan.steps),
           backup='installation-original.json', startup_sha256=hashlib.sha256(startup).hexdigest()))

    ram_applied = bridge_attempted = startup_attempted = False
    receipt = None
    try:
        require(_certain(io), 'Adapter uncertain before persistent staging')
        progress('正在保存禁用状态的自动重建组件…')
        runtime_deployment.stage(t, package, record)
        progress('正在安装两槽颜色数据和菜单…')
        receipt = transaction.execute(plan, io)
        require(receipt['ok'] and receipt['applied'], 'RAM/settings installation incomplete: ' + str(receipt))
        require(_certain(io, receipt), 'RAM adapter or durable receipt uncertain; no startup writes')
        ram_applied = True
        record('installation_bridge_intent', {})
        bridge_attempted = True
        persistence.replace_bridge(t, None, package['bridge.sh'])
        record('installation_startup_intent', {})
        startup_attempted = True
        persistence.edit_startup(t, bundle)
        transaction.check_snapshot(plan, io.capture(), len(plan.steps), record, 'Complete installation readback changed')
        require(_certain(io), 'Adapter uncertain before runtime activation')
        runtime_deployment.activate(t, package, record)
        transaction.check_snapshot(plan, io.capture(), len(plan.steps), record, 'Final RAM/settings readback changed after activation')
        color_sources.classify(io.color_sources.read(), source_original, plan.states[-1].as_dict()['regions'])
        require(t.read(persistence.SCRIPT) == bundle['states'][-1]
                and t.read(persistence.BRIDGE) == package['bridge.sh'], 'Final startup readback changed')
        require(_certain(io), 'Adapter uncertain after final readback')
        result = dict(ok=True, status='installed-readback-verified', needs_recovery=False,
                      startup_installed=True, cold_boot_verified=False, photo_verified=False,
                      message='安装数据已核对；请按说明检查菜单、冷启动提示音并手动切槽。')
        record('installation_complete', result)
        return result
    except Exception as exc:
        result = dict(ok=False, status='installation-failed', needs_recovery=True,
                      error=str(exc), ram_receipt=receipt)
        # Ambiguous device I/O never licenses additional writes through another
        # adapter. Keep the backup and explicit incomplete result for recovery.
        if not _certain(io, receipt):
            record('installation_needs_recovery', result)
            return result
        try:
            runtime_deployment.disable(t, package, record)
            actual_startup = t.read(persistence.SCRIPT)
            if startup_attempted and actual_startup == bundle['states'][-1]:
                persistence.edit_startup(t, persistence.startup_bundle(original), reverse=True)
            elif actual_startup != startup:
                raise RuntimeError('Startup outcome differs; preserve state')
            if t.exists(persistence.BRIDGE):
                require(bridge_attempted and t.read(persistence.BRIDGE) == package['bridge.sh'],
                        'Bridge outcome differs; preserve state')
                t.delete(persistence.BRIDGE, package['bridge.sh'])
            if ram_applied:
                restored = transaction.restore(plan, io)
                require(restored['ok'], 'RAM restore not established: ' + str(restored))
            else:
                transaction.check_snapshot(plan, io.capture(), 0, record, 'RAM/settings origin not established')
            io.color_sources.restore(source_original, initial['regions'], plan.states[-1].as_dict()['regions'])
            transaction.check_snapshot(plan, io.capture(), 0, record, 'Rollback RAM/settings changed after source restore')
            require(t.read(persistence.SCRIPT) == startup, 'Startup origin not restored')
            result.update(status='failed-original-restored', needs_recovery=False,
                          retained_disabled_files=True)
        except Exception as recovery:
            result['recovery_error'] = str(recovery)
        record('installation_failed', result)
        return result


def uninstall(io, t, backup_path, record):
    """Uninstall this exact revision using this camera's private original receipt.

    Current non-slot settings are preserved. Unknown/mixed/research packages and
    absent backups stop. An interrupted uninstall leaves the runtime disabled.
    """
    current, repeat = io.capture(), io.capture()
    saved, startup, bridge = private_backup.load(backup_path, current['fingerprint'])
    source_original = private_backup.load_color_sources(backup_path, current['fingerprint'])
    original_regions = saved.states[0].as_dict()['regions']
    target_regions = saved.states[-1].as_dict()['regions']
    color_sources.classify(io.color_sources.read(), source_original, target_regions)
    require(bridge is None, 'This first-install receipt unexpectedly replaces another bridge')
    original, armed = persistence.original_script(startup)
    require(not armed, 'Uninstall receipt is not a factory first installation')
    native, ui = runtime_inputs.derive(saved.states[0].as_dict()['regions'],
                                       io.kernel_capture(), private_backup.recipes())
    package = runtime_package.assemble(native, ui)
    io.set_ui_inputs(ui)
    plan = transaction.rebind_for_restore(saved, current, repeat)
    io.set_restore_plan(saved)
    bundle = persistence.startup_bundle(original)
    require(t.read(persistence.SCRIPT) == bundle['states'][-1], 'Startup no longer belongs to this installation')
    require(t.read(persistence.BRIDGE) == package['bridge.sh'], 'Bridge no longer belongs to this installation')
    record('uninstall_prepared', dict(backup=str(backup_path)))
    disabled = ram_restored = sources_restored = False
    try:
        require(_certain(io), 'Adapter uncertain before uninstall')
        runtime_deployment.disable(t, package, record)
        disabled = True
        result = transaction.restore(plan, io)
        require(result['ok'] and result.get('restored') and _certain(io, result),
                'RAM restore or durable receipt not established: ' + str(result))
        ram_restored = True
        transaction.check_snapshot(plan, io.capture(), 0, record, 'Restored complete RAM/settings state changed')
        io.color_sources.restore(source_original, original_regions, target_regions)
        sources_restored = True
        transaction.check_snapshot(plan, io.capture(), 0, record, 'Restored RAM/settings changed after source save')
        record('uninstall_startup_intent', {})
        persistence.edit_startup(t, bundle, reverse=True)
        t.delete(persistence.BRIDGE, package['bridge.sh'])
        runtime_deployment.cleanup(t, package, record)
        require(t.read(persistence.SCRIPT) == startup, 'Uninstall startup readback differs')
        require(not t.exists(persistence.BRIDGE), 'Uninstall bridge still exists')
        transaction.check_snapshot(plan, io.capture(), 0, record, 'Final uninstall RAM/settings readback changed')
        require(io.color_sources.read() == source_original, 'Final uninstall color sources changed')
    except Exception as exc:
        result = dict(ok=False, status='uninstall-needs-recovery', needs_recovery=True,
                      runtime_disabled=disabled, ram_restored=ram_restored,
                      color_sources_restored=sources_restored, error=str(exc))
        record('uninstall_needs_recovery', result)
        return result
    result = dict(ok=True, status='uninstalled-readback-verified', needs_recovery=False,
                  ram_restored=True, startup_restored=True, color_sources_restored=True,
                  cold_boot_verified=False, non_slot_settings_preserved=True)
    record('uninstall_complete', result)
    return result
