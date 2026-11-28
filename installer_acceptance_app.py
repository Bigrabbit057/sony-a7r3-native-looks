"""Private development acceptance entry; not the default read-only executable."""
import sys
from app import main

if __name__ == '__main__':
    if '--startup-smoke' in sys.argv or '--startup-check' in sys.argv:
        if len(sys.argv) != 3 or sys.argv[1] not in ('--startup-smoke', '--startup-check'):
            raise SystemExit('Expected --startup-check REPORT.json')
        from frozen_smoke import run
        raise SystemExit(run(sys.argv[2], acceptance=True))
    if '--installer-acceptance' not in sys.argv:
        sys.argv.append('--installer-acceptance')
    main()
