"""
Comparison of two MapChecker results (the GeoJSON written with json.enabled / --json, utils/geojson.py), e.g. of two
versions of a map: the issues new in the second result, fixed (only in the first one) and still present, matched by
their key (code + related ids, see utils.geojson.issue_key). Used by compare_results.py: text report (CI) and the
comparison window (utils/compare_window.py).
Only the issues found by MapChecker are compared, not the map itself: an edit that neither causes nor removes an issue
does not show. Both results should come from the same MapChecker and configuration (see differences()).
"""

import glob
import json
import os
from collections import Counter, defaultdict, namedtuple

from .geojson import FORMAT

STATUSES = ("new", "fixed", "kept")
STATUS_NAMES = {"new": "New", "fixed": "Fixed", "kept": "Still present"}
# An issue of the comparison: status new / fixed / kept; props: properties of its GeoJSON feature, in the second result
# (in the first one for a fixed issue); before: for a kept issue, its properties in the first result (message, position
# and p may have changed), None otherwise
Change = namedtuple("Change", "status props before")
# A result file: path, info (its "mapchecker" member: date, map, checks, options, summary), issues (properties of its
# features, in the order of the report)
Result = namedtuple("Result", "path info issues")


def load_result(path):
    """Reads a result file (Result); ValueError if it is not a GeoJSON written by MapChecker"""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f"{path}: cannot read it ({e})") from e
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection" or "mapchecker" not in data:
        raise ValueError(f"{path}: not a MapChecker result (GeoJSON written with json.enabled / --json)")
    info = data["mapchecker"]
    if not isinstance(info, dict) or info.get("format") != FORMAT:
        raise ValueError(f"{path}: result format {info.get('format') if isinstance(info, dict) else '?'} not "
                         f"supported (expected {FORMAT}), run MapChecker again")
    issues = [feat.get("properties") for feat in data.get("features", [])]
    if not all(isinstance(p, dict) and "key" in p and "code" in p for p in issues):
        raise ValueError(f"{path}: features without key / code properties")
    return Result(os.path.abspath(path), info, issues)


def compare(before, after):
    """
    The issues of the two results (Result) as [Change], matched by key: when a key is found a times in before and b
    times in after, the first min(a, b) are still present (kept), the other ones of after are new, those of before
    fixed. Ordered by status (new, fixed, kept), then in the order of the report
    """
    old = defaultdict(list)
    for props in before.issues:
        old[props["key"]].append(props)
    seen = Counter()
    changes = {status: [] for status in STATUSES}
    for props in after.issues:
        key = props["key"]
        k = seen[key]
        seen[key] += 1
        if k < len(old[key]):
            changes["kept"].append(Change("kept", props, old[key][k]))
        else:
            changes["new"].append(Change("new", props, None))
    for key, issues in old.items():
        changes["fixed"] += [Change("fixed", props, None) for props in issues[seen[key]:]]
    order = {id(props): k for k, props in enumerate(before.issues)}
    changes["fixed"].sort(key=lambda c: order[id(c.props)])
    return [c for status in STATUSES for c in changes[status]]


def differences(before, after):
    """Why the comparison may not only show changes of the map: the two runs differ in checks or options"""
    notes = []
    for field, what in (("checks", "checks"), ("options", "options")):
        a, b = before.info.get(field), after.info.get(field)
        if a == b:
            continue
        if isinstance(a, dict) and isinstance(b, dict):
            keys = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
            detail = ", ".join(f"{k} {a.get(k)} -> {b.get(k)}" for k in keys)
        elif isinstance(a, list) and isinstance(b, list):
            detail = ", ".join([f"-{c}" for c in a if c not in b] + [f"+{c}" for c in b if c not in a])
        else:
            detail = f"{a} -> {b}"
        notes.append(f"the two runs have different {what} ({detail}): some differences may come from them, not "
                     f"from the map")
    return notes


def code_table(changes):
    """{code: {"before": n, "after": n, "new": n, "fixed": n}}, codes in the order they appear in changes"""
    table = {}
    for c in changes:
        row = table.setdefault(c.props["code"], {"before": 0, "after": 0, "new": 0, "fixed": 0})
        row["before"] += c.status != "new"
        row["after"] += c.status != "fixed"
        if c.status != "kept":
            row[c.status] += 1
    return table


def describe(result):
    """One line describing a result: map, date, number of issues"""
    info = result.info
    return (f"{os.path.basename(info.get('map', '?'))}, {info.get('date', '?')}: "
            f"{len(result.issues)} issue{'' if len(result.issues) == 1 else 's'}")


def issue_line(props):
    """The issue as in the report: [WARNING code] message"""
    return f"[{props.get('severity', 'warning').upper()} {props['code']}] {props.get('message', '')}"


def report(before, after, changes, print_=print):
    """Text report of the comparison (compare_results.py --text); returns the number of new issues"""
    count = Counter(c.status for c in changes)
    print_(f"Before: {before.path} ({describe(before)})")
    print_(f"After:  {after.path} ({describe(after)})")
    for note in differences(before, after):
        print_(f"Note: {note}")
    print_(f"\nNew: {count['new']}, fixed: {count['fixed']}, still present: {count['kept']}")
    table = code_table(changes)
    if table:
        width = max(len(code) for code in table)
        print_(f"\n{'code':<{width}}  before  after    new  fixed")
        for code, row in table.items():
            print_(f"{code:<{width}}  {row['before']:>6} {row['after']:>6} {row['new']:>6} {row['fixed']:>6}")
    for status, title, sign in (("new", "New issues", "+"), ("fixed", "Fixed issues", "-")):
        lines = [c for c in changes if c.status == status]
        if lines:
            print_(f"\n{title}:")
            for c in lines:
                print_(f"  {sign} {issue_line(c.props)}")
    return count["new"]


def result_label(result):
    """Short name of a result in a list: date of the run (without the year), map and number of issues"""
    date = str(result.info.get("date", "?"))
    return f"{date[5:] if len(date) > 5 else date}  {os.path.basename(result.info.get('map', '?'))} " \
           f"({len(result.issues)})"


def recent_results(log_dir, limit=50):
    """
    The latest result files of the runs in log_dir (log.dir), newest first: [(path, label)], see result_label();
    files that cannot be read are left out
    """
    paths = sorted(glob.glob(os.path.join(log_dir, "*", "*.geojson")), key=lambda p: os.path.basename(p),
                   reverse=True)
    result = []
    for path in paths[:limit]:
        try:
            r = load_result(path)
        except ValueError:
            continue
        result.append((r.path, result_label(r)))
    return result
