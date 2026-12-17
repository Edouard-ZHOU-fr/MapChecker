"""
Tests of the comparison of two results (utils/compare.py, compare_results.py) and of its window
(utils/compare_window.py):
  cd MapChecker && python3 -m unittest discover -s tests -v
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_masque import BASE_DIR, write_crossing  # also puts libs/ and MapChecker/ on sys.path

import numpy as np  # noqa: E402

from utils import heatmap as hm  # noqa: E402
from utils.compare import Result, code_table, compare, differences, load_result, recent_results, report  # noqa: E402
from utils.context import MapContext  # noqa: E402
from utils.geojson import write_geojson  # noqa: E402
from utils.printer import Printer  # noqa: E402

OPTS = {"min_overlap_area": 1.0, "parallel_min_length": 10.0, "parallel_min_gap": 1.5, "turn_angle": 30.0,
        "turn_window": 30.0, "only_check_AOI": False}


def issue(key, code=None, message="", **props):
    return {"key": key, "code": code or key.split(":")[0], "message": message, **props}


class CompareSetup(unittest.TestCase):
    """Two results of the crossing of test_masque.py, in logs/<run>/ as written by check_lanelet_map.py"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.map_path = os.path.join(self.tmp, "map.osm")
        write_crossing(self.map_path)  # lanelets 21 along +x and 22 along +y crossing at x ~ 30, y ~ 1.75
        self.logs = os.path.join(self.tmp, "logs")
        # before: missing right_of_way 21/22, 21 and 22 without turn_direction;
        # after: the same right_of_way, 22 with another message, 21 fixed, a new right_of_way ERROR
        self.before = self.result("map_check_20261107_100000", "2026-11-07 10:00:00", [
            ("right_of_way", "right_of_way.missing", "lanelet 21 / 22: crossing", ("21", "22"), (29.75, 1.75)),
            ("turn_direction", "turn_direction.missing_straight", "lanelet 21: straight", ("21",), None),
            ("turn_direction", "turn_direction.missing_straight", "lanelet 22: straight", ("22",), None)])
        self.after = self.result("map_check_20261107_110000", "2026-11-07 11:00:00", [
            ("right_of_way", "right_of_way.missing", "lanelet 21 / 22: crossing", ("21", "22"), (29.75, 1.75)),
            ("turn_direction", "turn_direction.missing_straight", "lanelet 22: straight, angle +1°", ("22",), None),
            ("right_of_way", "right_of_way.no_overlap", "right_of_way 40: lanelet 21 and 22 do not overlap",
             ("40", "21", "22"), (5.0, 1.75))])

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def result(self, run, date, issues, options=None):
        """A result file written by utils/geojson.py in logs/<run>/, with the issues
        [(check, code, message, ids, pos or None)]"""
        out = Printer(False)
        with contextlib.redirect_stdout(io.StringIO()):
            for check, code, text, ids, pos in issues:
                out.issue(check, code, text, ids, pos=pos)
        os.makedirs(os.path.join(self.logs, run))
        path = os.path.join(self.logs, run, f"{run}.geojson")
        write_geojson(path, out, MapContext.from_file(self.map_path, OPTS),
                      {"map": self.map_path, "checks": ["turn_direction", "right_of_way"],
                       "options": options or {"turn_angle": 30.0}}, 30.0)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["mapchecker"]["date"] = date
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return path


class CompareTest(CompareSetup):
    def test_compare(self):
        before, after = load_result(self.before), load_result(self.after)
        changes = compare(before, after)
        self.assertEqual([(c.status, c.props["key"]) for c in changes], [
            ("new", "right_of_way.no_overlap:21/22/40"),
            ("fixed", "turn_direction.missing_straight:21"),
            ("kept", "right_of_way.missing:21/22"),
            ("kept", "turn_direction.missing_straight:22")])
        kept = changes[3]
        self.assertEqual((kept.before["message"], kept.props["message"]),
                         ("lanelet 22: straight", "lanelet 22: straight, angle +1°"))
        self.assertEqual(code_table(changes)["turn_direction.missing_straight"],
                         {"before": 2, "after": 1, "new": 0, "fixed": 1})
        self.assertEqual(differences(before, after), [])

        lines = []
        self.assertEqual(report(before, after, changes, lines.append), 1)
        text = "\n".join(lines)
        self.assertIn("New: 1, fixed: 1, still present: 2", text)
        self.assertIn("  + [ERROR right_of_way.no_overlap] right_of_way 40: lanelet 21 and 22 do not overlap", text)
        self.assertIn("  - [WARNING turn_direction.missing_straight] lanelet 21: straight", text)

    def test_same_key_and_differences(self):
        """Issues with the same key are matched one by one; different options are noted"""
        info = {"checks": ["a"], "options": {"x": 1}}
        before = Result("b", info, [issue("a.b:1", message="one"), issue("a.b:1", message="two")])
        after = Result("a", {"checks": ["a", "c"], "options": {"x": 2}}, [issue("a.b:1", message="one")])
        self.assertEqual([(c.status, c.props["message"]) for c in compare(before, after)],
                         [("fixed", "two"), ("kept", "one")])
        notes = differences(before, after)
        self.assertEqual(len(notes), 2)
        self.assertIn("different checks (+c)", notes[0])
        self.assertIn("different options (x 1 -> 2)", notes[1])

    def test_load_errors_and_recent(self):
        bad = os.path.join(self.tmp, "bad.geojson")
        for content, message in (("not json", "cannot read"), ('{"type": "FeatureCollection", "features": []}',
                                                               "not a MapChecker result")):
            with open(bad, "w", encoding="utf-8") as f:
                f.write(content)
            with self.assertRaisesRegex(ValueError, message):
                load_result(bad)
        shutil.copy(bad, os.path.join(self.logs, "map_check_20261107_110000", "x.geojson"))  # left out
        self.assertEqual(recent_results(self.logs), [(self.after, "11-07 11:00:00  map.osm (3)"),
                                                     (self.before, "11-07 10:00:00  map.osm (3)")])

    def test_cli(self):
        def run(*args):
            return subprocess.run([sys.executable, os.path.join(BASE_DIR, "compare_results.py"), *args],
                                  capture_output=True, text=True)

        r = run("--text", self.before, self.after)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("New: 1, fixed: 1, still present: 2", r.stdout)
        r = run("--text", self.before, self.before)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("New: 0, fixed: 0, still present: 3", r.stdout)
        for args, message in ((("--text", self.before), "two result files"), (("--text",), "needs the two"),
                              (("--text", self.before, "nope.geojson"), "not found"),
                              (("--text", self.before, self.map_path), "cannot read")):
            r = run(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertIn(message, r.stderr)


class WindowTest(CompareSetup):
    def setUp(self):
        super().setUp()
        self.root = hm._tk_root()
        if self.root is None:
            self.skipTest("no display")
        self.root.withdraw()
        from utils.compare_window import CompareWindow

        self.win = CompareWindow(self.root, self.logs)  # the two latest runs are chosen, not compared yet
        self.win.canvas.resize(type("Event", (), {"width": 900, "height": 600})())
        self.win.canvas.draw()

    def tearDown(self):
        if getattr(self, "root", None) is not None:
            self.win.close()
        super().tearDown()

    def details(self):
        return self.win.details.get("1.0", "end")

    def click(self, xy):
        from matplotlib.backend_bases import MouseEvent

        canvas = self.win.canvas
        pixel = self.win.ax.transData.transform(xy)
        for name in ("button_press_event", "button_release_event"):
            canvas.callbacks.process(name, MouseEvent(name, canvas, *pixel, button=1))
        self.root.update()

    def test_window(self):
        win = self.win
        self.assertEqual([box.get() for box in win.choices], ["11-07 10:00:00  map.osm (3)",
                                                              "11-07 11:00:00  map.osm (3)"])
        self.assertIn("Choose the two results", self.details())
        win.run_compare()
        self.root.update()
        self.assertEqual(win.header_name.cget("text"), "map.osm  →  map.osm")
        self.assertEqual(sorted(win.lanelets), ["21", "22"])
        self.assertEqual([win.rows[s][-1].cget("text") for s in ("new", "fixed", "kept")], ["1", "1", "2"])
        self.assertEqual(win.tree.get_children(), ("status:new", "status:fixed", "status:kept"))
        self.assertEqual(win.tree.get_children("status:fixed"), ("code:fixed:turn_direction.missing_straight",))

        # an issue still present whose message changed: before and after in the details, in the column on the right
        self.assertFalse(win.details_shown)
        win.tree.selection_set(["change:3"])
        self.root.update()
        self.assertTrue(win.details_shown)
        self.assertIn("Still present  ·  turn_direction.missing_straight", self.details())
        self.assertIn("lanelet 22: straight, angle +1°", self.details())
        self.assertIn("before  [WARNING turn_direction.missing_straight] lanelet 22: straight\n", self.details())

        # click on the new ERROR: selected in the list; on lanelet 21 far from the issues; on empty space
        win.toolbar.home()
        win.canvas.draw()
        self.click((5.0, 1.75))
        self.assertEqual(win.tree.selection(), ("change:0",))
        self.assertIn("New  ·  right_of_way.no_overlap", self.details())
        self.click((55.0, 1.75))
        self.assertEqual(win.tree.selection(), ())
        self.assertTrue(self.details().startswith("lanelet 21\n"))
        self.assertIn("1 new, 1 fixed, 1 still present", self.details())
        self.click((55.0, 25.0))
        self.assertIn("Select an issue", self.details())
        self.assertFalse(win.details_shown)  # closed with the selection

        # hidden new issues cannot be clicked
        win._flip("new")
        self.assertFalse(win.points["new"].get_visible())
        self.click((5.0, 1.75))
        self.assertEqual(win.tree.selection(), ())

        # swap: what was fixed is new, and the other way round
        win.swap()
        self.root.update()
        self.assertEqual([win.rows[s][-1].cget("text") for s in ("new", "fixed", "kept")], ["1", "1", "2"])
        self.assertEqual(win.tree.get_children("status:new"), ("code:new:turn_direction.missing_straight",))
        self.assertFalse(win.points["new"].get_visible())  # stays hidden
        fixed = [c.props["key"] for c in win.changes if c.status == "fixed"]
        self.assertEqual(fixed, ["right_of_way.no_overlap:21/22/40"])
        np.testing.assert_allclose(win.pts[[i for i, c in enumerate(win.changes) if c.status == "fixed"][0]],
                                   [5.0, 1.75])

    def test_choose_file(self):
        """A file chosen with … (here directly) is added to both lists; an unreadable file is noted"""
        win = self.win
        other = os.path.join(self.tmp, "other.geojson")
        shutil.copy(self.after, other)
        self.assertTrue(win._choose(1, other))
        self.assertEqual(win.choices[1].get(), "11-07 11:00:00  map.osm (3) #2")
        self.assertIn("11-07 11:00:00  map.osm (3) #2", win.choices[0].cget("values"))
        self.assertFalse(win._choose(0, self.map_path))
        self.assertIn("cannot read", win.notice.cget("text"))


if __name__ == "__main__":
    unittest.main()
