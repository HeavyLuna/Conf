"""One transaction for all targets sharing the same routing policy."""
import argparse
from tools.pipeline import run
from tools.profiles import TARGETS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--init', action='store_true', help='Reuse local checkouts or clone missing sources')
    mode.add_argument('--update', action='store_true', help='Fast-forward upstreams before building')
    mode.add_argument('--check', action='store_true', help='Check offline, without publishing')
    mode.add_argument('--check-release', action='store_true', help='Check indexed release snapshot (no publishing)')
    parser.add_argument('--platform', choices=['all', *TARGETS], default='all',
                        help='Compatibility selector; builds always include all dependent outputs')
    args = parser.parse_args()
    try:
        run(args.update, args.check or args.check_release, args.check_release)
    except (ValueError, OSError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
