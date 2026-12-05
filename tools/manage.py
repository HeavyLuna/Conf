"""Dispatch rule maintenance to a registered platform."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
# Register a generator and validator when a new platform is implemented.
PLATFORMS = {'surge': ('tools.surge.sync', 'tools.surge.test_rules')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--init', action='store_true', help='Initialize from local upstreams, cloning missing ones (default)')
    mode.add_argument('--update', action='store_true', help='Refresh upstreams and rebuild outputs')
    mode.add_argument('--check', action='store_true', help='Run offline validators without rebuilding or cloning')
    parser.add_argument('--platform', choices=['all', *PLATFORMS], default='all',
                        help='Platform directory to process (default: all implemented platforms)')
    args = parser.parse_args()
    selected = PLATFORMS if args.platform == 'all' else (args.platform,)
    for name in selected:
        generator, validator = PLATFORMS[name]
        if not args.check:
            flags = ['--refresh'] if args.update else []
            subprocess.run([sys.executable, '-B', '-m', generator, *flags], cwd=ROOT, check=True)
        subprocess.run([sys.executable, '-B', '-m', validator], cwd=ROOT, check=True)
        if name == 'surge':
            subprocess.run([sys.executable, '-B', '-m', 'tools.surge.modules'], cwd=ROOT, check=True)


if __name__ == '__main__':
    main()
