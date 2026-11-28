"""Windows UI preview entry point. Hardware access is never enabled here."""
import sys
from app import main

if __name__ == '__main__':
    if '--demo' not in sys.argv:
        sys.argv.append('--demo')
    main()
