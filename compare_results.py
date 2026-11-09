#!/usr/bin/env python3
"""
Compares two MapChecker results (the .geojson written next to the log with json.enabled / --json), e.g. of two
versions of a map: which issues are new, which are fixed, which are still present (utils/compare.py). Only the issues
found by MapChecker are compared, not the map itself; both results should come from the same MapChecker and
configuration (a note says when their checks or options differ).

Usage:
  python3 compare_results.py                    # window: choose the two results in it (latest runs of log.dir)
  python3 compare_results.py BEFORE AFTER       # window showing the comparison of the two files
  python3 compare_results.py BEFORE AFTER --text   # text report, no window (CI)

The window (utils/compare_window.py) looks and works like the heatmap window: the map with the new issues in red, the
fixed ones in green and those still present in grey, the list of the issues by status and code, their details.
Without a display, the text report is printed instead when both files are given.
Exit code: 0 no new issue, 1 new issues (in the comparison shown or printed), 2 option, file or environment error.
"""

import argparse
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# third-party libraries installed by install.sh in libs/, first, as in check_lanelet_map.py
sys.path.insert(0, os.path.join(BASE_DIR, "libs"))
if "mpl_toolkits" in sys.modules:
    sys.modules["mpl_toolkits"].__path__.insert(0, os.path.join(BASE_DIR, "libs", "mpl_toolkits"))

from utils.compare import compare, load_result, report  # noqa: E402
from utils.config import DEFAULT_CONFIG_PATH, load_config  # noqa: E402


def parse_args():
    parser = argparse.ArgumentParser(description="Compare two MapChecker results (.geojson of json.enabled / --json): "
                                                 "new, fixed and still present issues")
    parser.add_argument("files", nargs="*", metavar="BEFORE AFTER",
                        help="the result before and the result after; in the window they can also be chosen")
    parser.add_argument("--text", action="store_true", help="print the comparison instead of opening the window")
    parser.add_argument("-c", "--config", help="config file whose log.dir lists the latest runs in the window, "
                                               "default: config/config.yaml")
    args = parser.parse_args()
    if len(args.files) not in (0, 2):
        parser.error("give two result files (before, after), or none to choose them in the window")
    if args.text and not args.files:
        parser.error("--text needs the two result files")
    return parser, args


def text_report(parser, before, after):
    try:
        old, new = load_result(before), load_result(after)
    except ValueError as e:
        parser.error(str(e))
    return 1 if report(old, new, compare(old, new)) else 0


def main():
    parser, args = parse_args()
    for path in args.files:
        if not os.path.isfile(path):
            parser.error(f"result file not found: {path}")
    if args.text:
        return text_report(parser, *args.files)

    config_path = args.config or DEFAULT_CONFIG_PATH
    if not os.path.isfile(config_path):
        parser.error(f"config file not found: {config_path}")
    log_dir = load_config(config_path)["log"]["dir"]

    from utils.heatmap import _tk_root

    root = _tk_root()
    if root is None:
        if args.files:
            print("No display available: text report instead of the window")
            return text_report(parser, *args.files)
        parser.error("no display available for the window: give the two result files with --text")
    from utils.compare_window import CompareWindow

    window = CompareWindow(root, log_dir, *args.files)
    root.mainloop()
    return 1 if any(c.status == "new" for c in window.changes) else 0


if __name__ == "__main__":
    sys.exit(main())
