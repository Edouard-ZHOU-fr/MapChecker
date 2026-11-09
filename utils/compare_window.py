"""
Comparison window (IHM) of compare_results.py: two MapChecker results (GeoJSON of json.enabled / --json) chosen in the
window, compared as in utils/compare.py, with the look and map navigation of the heatmap window (utils/ihm.py):
  - side panel: the two results (the latest runs of log.dir in a list, or any file with "…"), swap, Compare; notes
    when the two runs differ in checks or options; numbers (new, fixed, still present); legend (click a status to
    show / hide its points); go to a lanelet by id; list of the issues by status and code (click, or ↑ / ↓: the map
    goes to the selection)
  - details (far right, opens when something is selected, closes when the selection is cleared or with its ✕): the
    selection, for an issue still present its message before and after when it changed
  - map: the lanelets of the map of the second result (of the first one if its file is gone), new issues in red, fixed
    ones in green (at their position in the first result), those still present in grey; click an issue or a lanelet
    for its details
"""

import os
import tkinter as tk
from collections import Counter
from tkinter import filedialog, ttk

import numpy as np
from matplotlib.collections import PolyCollection
from matplotlib.figure import Figure

from .compare import (STATUS_NAMES, STATUSES, compare, differences, issue_line, load_result, recent_results,
                      result_label)
from .ihm import (BG, BORDER, CARD, ERROR_INK, HOVER, INK, INK_2, LANELET_EDGE, LANELET_FACE, MUTED, PANEL_WIDTH,
                  WARNING_INK, MapWindow, count_text)
from .lanelet_map import load_map

KEYS = (("Drag", "pan"), ("Wheel", "zoom"), ("Click", "issue / lanelet details"), ("↑ ↓", "next in the list"),
        ("Esc", "clear"))
NO_SELECTION = "Select an issue in the list, or click on the map"
NO_RESULTS = "Choose the two results to compare (before, after), then Compare"
# Points of each status on the map and in the legend
STATUS_STYLE = {
    "new": dict(marker="o", s=34, facecolors="#e03131", edgecolors="#1f1f1f", linewidths=0.7),
    "fixed": dict(marker="o", s=34, facecolors="#2f9e44", edgecolors="#1f1f1f", linewidths=0.7),
    "kept": dict(marker="o", s=16, facecolors="white", edgecolors="#6b6b66", linewidths=0.8),
}
STATUS_ZORDER = {"kept": 4, "fixed": 4.5, "new": 5}
STATUS_INK = {"new": ERROR_INK, "fixed": "#2b7a3d", "kept": MUTED}
SIGNS = {"new": "+", "fixed": "-", "kept": "="}
ICON_SIZE = (22, 16)
RADIUS = 30.0              # going to issues: space around them (m), as heatmap.radius
MAX_DETAIL_LINES = 300     # issues listed in the details of a group
EMPTY_EXTENT = (0.0, 0.0, 100.0, 100.0)


class CompareWindow(MapWindow):
    """
    The comparison window in the Tk main window root. log_dir: where the latest runs are listed (log.dir); before /
    after: result files chosen at first, compared at once when both are given
    """

    no_selection = NO_SELECTION

    def __init__(self, root, log_dir, before=None, after=None):
        super().__init__(root, "MapChecker compare")
        self.log_dir = log_dir
        self.before = self.after = None  # compared results (utils.compare.Result)
        self.changes = []                # [utils.compare.Change]
        self.pts = np.empty((0, 2))      # position of each change, nan when it has none
        self.map_note = ""               # why the lanelets are not drawn
        self.set_lanelets({}, EMPTY_EXTENT)
        self.header_name, self.header_note = self._build_header("result comparison", "choose two results", "")
        left, panel = self._main_area(KEYS)
        width, height = self.size
        self._build_map(left, (width - PANEL_WIDTH - 40, height - 130))
        self._build_panel(panel)
        if before:
            self._choose(0, before)
        if after:
            self._choose(1, after)
        if before and after:
            self.run_compare()
        else:
            self._show_selection([], move=False)  # what to do first

    # ---- look

    def _icon(self, status, faded=False):
        """Legend icon of a status, drawn like its points; faded: hidden"""
        fig = Figure(figsize=(ICON_SIZE[0] / 100, ICON_SIZE[1] / 100), dpi=100)
        fig.patch.set_facecolor(CARD)
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set_axis_off()
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.scatter([0.5], [0.5], alpha=0.25 if faded else 1.0, **STATUS_STYLE[status])
        return self._png_image(fig)

    # ---- map

    def _draw_map(self, ax):
        """Lanelets, then the issue points of each status; a hint while nothing is compared"""
        if self.lanelets:
            ax.add_collection(PolyCollection([ll.polygon for ll in self.lanelets.values()], facecolors=LANELET_FACE,
                                             edgecolors=LANELET_EDGE, linewidths=0.3, zorder=1))
        self.points = {}
        for status in STATUSES:
            sel = self._of_status(status)
            pts = self.pts[sel] if len(sel) else np.empty((0, 2))
            self.points[status] = ax.scatter(pts[:, 0], pts[:, 1], zorder=STATUS_ZORDER[status],
                                             **STATUS_STYLE[status])
            if hasattr(self, "shown"):
                self.points[status].set_visible(self.shown[status].get())
        if not self.changes and not self.lanelets:
            ax.text(0.5, 0.5, NO_RESULTS if self.before is None else "No issue in either result",
                    transform=ax.transAxes, ha="center", va="center", color=MUTED, fontsize=11)

    def _of_status(self, status):
        """Indices of the changes of status that have a position"""
        return [i for i, c in enumerate(self.changes) if c.status == status and np.isfinite(self.pts[i]).all()]

    def _click(self, event):
        """Click on the map: an issue point (selected in the list), otherwise a lanelet, otherwise clears"""
        shown = np.array([self.shown[c.status].get() for c in self.changes], dtype=bool)
        hits = self._points_hit(self.pts, event, shown)
        if hits:
            iids = [f"change:{i}" for i in hits]
            self._select(iids)
            self._show_selection(iids, move=False)
            self.tree.focus_set()  # ↑ / ↓ then continue from this issue
            return
        ids = self._lanelets_at(event.xdata, event.ydata)
        self._select([])
        if ids:
            self._show_lanelets(ids)
        else:
            self._show_selection([], move=False)

    def _highlight(self, changes, ids):
        """Outlines the lanelets ids and circles the points of changes"""
        pts = self.pts[changes] if len(changes) else np.empty((0, 2))
        self._highlight_at(pts[np.isfinite(pts).all(axis=1)], ids)

    # ---- side panel

    def _build_panel(self, panel):
        self._build_files(panel).pack(fill=tk.X)
        self.numbers = tk.Frame(panel, background=BG)
        self.numbers.pack(fill=tk.X, pady=(10, 0))
        self._fill_numbers()
        self._build_legend(panel).pack(fill=tk.X, pady=(10, 0))
        self._build_search(panel).pack(fill=tk.X, pady=10)
        self._build_tree(panel).pack(fill=tk.BOTH, expand=True)  # details: in the column on the right (utils/ihm.py)
        for status in STATUSES:
            self.details.tag_configure(status, foreground=STATUS_INK[status], font=self.f_mono_bold, spacing1=7)

    def _build_files(self, master):
        """The two results: a list of the latest runs, or any file with …; swap; Compare; notes"""
        card, body = self._card(master, "Results", "before → after")
        self.recent = recent_results(self.log_dir)
        self.labels = {label: path for path, label in self.recent}  # label shown in the lists -> file
        self.choices = []
        for k, name in enumerate(("Before", "After")):
            self._label(body, name, self.f_small, MUTED, anchor="w").pack(fill=tk.X, pady=(0 if k == 0 else 6, 2))
            row = tk.Frame(body, background=CARD)
            row.pack(fill=tk.X)
            box = ttk.Combobox(row, state="readonly", values=[label for _, label in self.recent], font=self.f_body)
            box.pack(side=tk.LEFT, fill=tk.X, expand=True)
            ttk.Button(row, text="…", width=3, command=lambda k=k: self._browse(k)).pack(side=tk.LEFT, padx=(6, 0))
            self.choices.append(box)
        if len(self.recent) >= 2:  # the two latest runs by default
            self.choices[0].set(self.recent[1][1])
            self.choices[1].set(self.recent[0][1])
        buttons = tk.Frame(body, background=CARD)
        buttons.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(buttons, text="Compare", style="Accent.TButton", command=self.run_compare).pack(side=tk.RIGHT)
        ttk.Button(buttons, text="⇅ Swap", command=self.swap).pack(side=tk.RIGHT, padx=(0, 8))
        self.notice = self._label(body, "" if self.recent else f"No result in {self.log_dir}: choose files with …",
                                  self.f_small, WARNING_INK, anchor="w", justify="left", wraplength=PANEL_WIDTH - 40)
        self.notice.pack(fill=tk.X, pady=(8, 0))
        body.bind("<Configure>", lambda event: self.notice.configure(wraplength=max(event.width - 4, 100)))
        return card

    def _choose(self, k, path):
        """Result file path chosen as before (k = 0) or after (k = 1); False if it cannot be read (see the notes)"""
        path = os.path.abspath(path)
        label = next((lab for lab, p in self.labels.items() if p == path), None)
        if label is None:
            try:
                label = base = result_label(load_result(path))
            except ValueError as e:
                self.notice.configure(text=str(e), foreground=ERROR_INK)
                return False
            n = 1
            while label in self.labels:  # two results with the same name
                n += 1
                label = f"{base} #{n}"
        self.labels[label] = path
        box = self.choices[k]
        if label not in box.cget("values"):
            for b in self.choices:
                b.configure(values=[label, *[v for v in b.cget("values") if v != label]])
        box.set(label)
        return True

    def _browse(self, k):
        current = self.labels.get(self.choices[k].get())
        path = filedialog.askopenfilename(
            parent=self.root, title=f"MapChecker result ({'before' if k == 0 else 'after'})",
            initialdir=os.path.dirname(current) if current else self.log_dir,
            filetypes=[("MapChecker results", "*.geojson"), ("All files", "*")])
        if path:
            self._choose(k, path)

    def swap(self):
        before, after = (box.get() for box in self.choices)
        self.choices[0].set(after)
        self.choices[1].set(before)
        if self.before is not None:
            self.run_compare()

    def run_compare(self):
        """Compares the two chosen results and shows the comparison; an error is shown in the notes"""
        paths = [self.labels.get(box.get()) for box in self.choices]
        if not all(paths):
            self.notice.configure(text="Choose the result before and the result after", foreground=WARNING_INK)
            return
        try:
            before, after = (load_result(p) for p in paths)
        except ValueError as e:
            self.notice.configure(text=str(e), foreground=ERROR_INK)
            return
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            self._show_comparison(before, after)
        finally:
            self.root.configure(cursor="")

    def _show_comparison(self, before, after):
        self.before, self.after = before, after
        self.changes = compare(before, after)
        self.pts = np.array([[np.nan if c.props.get(k) is None else c.props[k] for k in ("x", "y")]
                             for c in self.changes], dtype=float).reshape(-1, 2)
        lanelets = self._load_lanelets(after, before)
        notes = differences(before, after) + ([self.map_note] if self.map_note else [])
        self.notice.configure(text="\n".join(f"Note: {n}" for n in notes), foreground=WARNING_INK)

        located = self.pts[np.isfinite(self.pts).all(axis=1)]
        boxes = [ll.polygon for ll in lanelets.values()] + ([located] if len(located) else [])
        if boxes:
            allpts = np.vstack(boxes)
            lo, hi = allpts.min(axis=0) - RADIUS / 2, allpts.max(axis=0) + RADIUS / 2
            extent = (*lo, *hi)
        else:
            extent = EMPTY_EXTENT
        self.set_lanelets(lanelets, extent)
        self.redraw_map()

        name = lambda r: os.path.basename(r.info.get("map", "?"))  # noqa: E731
        self.header_name.configure(text=f"{name(before)}  →  {name(after)}")
        self.header_note.configure(text=f"before {before.info.get('date', '?')}   ·   "
                                        f"after {after.info.get('date', '?')}")
        self._fill_numbers()
        count = Counter(c.status for c in self.changes)
        for status in STATUSES:
            self.rows[status][-1].configure(text=f"{count[status]}")
        self._fill_tree()
        self._show_selection([], move=False)

    def _load_lanelets(self, *results):
        """Lanelets of the map of the first result whose map file still exists; {} and self.map_note otherwise"""
        self.map_note = ""
        for r in results:
            path = r.info.get("map")
            if path and os.path.isfile(path):
                try:
                    return load_map(path).lanelets
                except Exception as e:  # noqa: BLE001 (any problem of the map file: drawn without lanelets)
                    self.map_note = f"cannot read the map {path} ({type(e).__name__}: {e}), lanelets not drawn"
                    return {}
        self.map_note = "map file not found (" + ", ".join(sorted({r.info.get("map", "?") for r in results})) \
            + "), lanelets not drawn"
        return {}

    def _fill_numbers(self):
        """Number tiles: new, fixed, still present, issues before → after"""
        for child in self.numbers.winfo_children():
            child.destroy()
        count = Counter(c.status for c in self.changes)
        compared = self.before is not None
        numbers = [(STATUS_NAMES[s], f"{count[s]}" if compared else "–", STATUS_INK[s] if count[s] else INK)
                   for s in STATUSES]
        numbers.append(("Before → after", f"{len(self.before.issues)} → {len(self.after.issues)}" if compared
                        else "–", INK))
        for k, (label, value, color) in enumerate(numbers):
            tile = tk.Frame(self.numbers, background=CARD, highlightthickness=1, highlightbackground=BORDER,
                            highlightcolor=BORDER)
            tile.grid(row=k // 2, column=k % 2, sticky="nsew", padx=(0 if k % 2 == 0 else 8, 0),
                      pady=(0 if k < 2 else 8, 0))
            self._label(tile, label, self.f_small, MUTED, anchor="w").pack(fill=tk.X, padx=10, pady=(6, 0))
            self._label(tile, value, self.f_value, color, anchor="w").pack(fill=tk.X, padx=10, pady=(0, 5))
        for column in range(2):
            self.numbers.columnconfigure(column, weight=1, uniform="tile")

    def _build_legend(self, master):
        """The statuses: a click shows / hides their points"""
        card, body = self._card(master, "Legend", "click a status to show / hide it")
        self.shown, self.rows = {}, {}
        for status in STATUSES:
            self.shown[status] = tk.BooleanVar(master=self.root, value=True)
            row = tk.Frame(body, background=CARD, cursor="hand2")
            row.pack(fill=tk.X)
            images = (self._icon(status), self._icon(status, faded=True))
            icon = tk.Label(row, image=images[0], background=CARD)
            icon.pack(side=tk.LEFT, padx=(4, 8), pady=2)
            name = self._label(row, STATUS_NAMES[status])
            name.pack(side=tk.LEFT)
            hint = self._label(row, {"new": "only after", "fixed": "only before", "kept": "in both"}[status],
                               self.f_small, MUTED)
            hint.pack(side=tk.LEFT, padx=(6, 0))
            number = self._label(row, "", foreground=INK_2)
            number.pack(side=tk.RIGHT, padx=(0, 6))
            widgets = [row, icon, name, hint, number]
            for widget in widgets:
                widget.bind("<Button-1>", lambda event, s=status: self._flip(s))
                widget.bind("<Enter>", lambda event, s=status: self._hover(s, True))
                widget.bind("<Leave>", lambda event, s=status: self._hover(s, False))
            self.rows[status] = (widgets, icon, images, name, number)
        return card

    def _hover(self, status, on):
        for widget in self.rows[status][0]:
            widget.configure(background=HOVER if on else CARD)

    def _flip(self, status):
        self.shown[status].set(not self.shown[status].get())
        self._toggle(status)

    def _toggle(self, status):
        """Shows / hides the points of status as self.shown[status]"""
        shown = self.shown[status].get()
        self.points[status].set_visible(shown)
        _, icon, images, name, number = self.rows[status]
        icon.configure(image=images[0] if shown else images[1])
        name.configure(foreground=INK if shown else MUTED)
        number.configure(foreground=INK_2 if shown else MUTED)
        self.canvas.draw_idle()

    def _build_tree(self, master):
        card, body = self._card(master, "Issues", "↑ ↓ to step")
        self.tree = tree = ttk.Treeview(body, columns=("p",), selectmode="extended", show="tree", height=8)
        tree.column("#0", width=200, minwidth=120, stretch=True)
        tree.column("p", width=56, minwidth=56, stretch=False, anchor="e")
        tree.tag_configure("group", font=self.f_bold)
        tree.tag_configure("error", foreground=ERROR_INK)
        self._scrollbar(body, tree)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree.bind("<<TreeviewSelect>>", self._on_select)
        return card

    def _fill_tree(self):
        """Statuses (new, fixed, still present), the codes of each, then their issues"""
        tree = self.tree
        tree.delete(*tree.get_children())
        for status in STATUSES:
            changes = [i for i, c in enumerate(self.changes) if c.status == status]
            tree.insert("", "end", f"status:{status}", text=f" {STATUS_NAMES[status]} ({len(changes)})",
                        image=self.rows[status][2][0], open=status != "kept", tags=("group",))
            codes = {}
            for i in changes:
                codes.setdefault(self.changes[i].props["code"], []).append(i)
            for code, members in codes.items():
                tree.insert(f"status:{status}", "end", f"code:{status}:{code}", text=f"{code} ({len(members)})",
                            open=status != "kept")
                for i in members:
                    props = self.changes[i].props
                    text = props.get("message", "").split(" | ", 1)[0]
                    error = props.get("severity") == "error"
                    value = "ERROR" if error else "" if props.get("p") is None else f"p {props['p']:.2f}"
                    tree.insert(f"code:{status}:{code}", "end", f"change:{i}", text=text, values=(value,),
                                tags=("error",) if error else ())
        tree.focus_set()

    # ---- selection

    def _changes_of(self, iid):
        kind, rest = iid.split(":", 1)
        if kind == "change":
            return [int(rest)]
        if kind == "status":
            return [i for i, c in enumerate(self.changes) if c.status == rest]
        status, code = rest.split(":", 1)
        return [i for i, c in enumerate(self.changes) if c.status == status and c.props["code"] == code]

    def _lines(self, changes):
        """Lines of the issues: status sign, then the line of the report; before / after when the message changed"""
        lines = []
        for i in changes[:MAX_DETAIL_LINES]:
            c = self.changes[i]
            sign = (f"{SIGNS[c.status]} ", c.status)
            if c.before is not None and c.before.get("message") != c.props.get("message"):
                lines.append([sign, ("before  ", "muted")] + self._report_line(issue_line(c.before)))
                lines.append([("  ", "muted"), ("after   ", "muted")] + self._report_line(issue_line(c.props)))
            else:
                lines.append([sign] + self._report_line(issue_line(c.props)))
        if len(changes) > MAX_DETAIL_LINES:
            lines.append((f"… and {len(changes) - MAX_DETAIL_LINES} more", "muted"))
        return lines

    def _lanelet_ids(self, changes):
        return sorted({lid for i in changes for lid in self.changes[i].props.get("ids", {}).get("lanelet", [])},
                      key=int)

    def _show_selection(self, iids, move):
        """Details and highlight of the list items iids; move: the map goes to them"""
        if not iids:
            self._highlight([], [])
            self._set_details([(self.no_selection if self.before is not None else NO_RESULTS, "muted")], show=False)
            return
        changes = sorted({i for iid in iids for i in self._changes_of(iid)})
        ids = self._lanelet_ids(changes)
        if len(changes) == 1:
            c = self.changes[changes[0]]
            props = c.props
            what = props.get("title") or props["code"]
            p = props.get("p")
            head = [(f"{STATUS_NAMES[c.status]}  ·  {props['code']}" + ("" if p is None else f"  ·  p = {p:.2f}"),
                     "title"),
                    (f"{what}  ·  " + "  ".join(f"{kind} {' / '.join(v)}" for kind, v in props.get("ids", {}).items())
                     + ("" if props.get("x") is None else f"  ·  ({props['x']:.1f}, {props['y']:.1f})"), "muted")]
        elif len(iids) == 1 and not iids[0].startswith("change:"):
            head = [(self.tree.item(iids[0], "text").strip(), "title"),
                    (f"lanelets: {' '.join(ids) or '-'}", "muted")]
        else:
            head = [(count_text(len(changes), "issue"), "title"), (f"lanelets: {' '.join(ids) or '-'}", "muted")]
        self._set_details(head + self._lines(changes))
        self._highlight(changes, ids)
        located = self.pts[changes]
        located = located[np.isfinite(located).all(axis=1)]
        if move and len(located):
            self._goto(located, RADIUS, 1.5 * RADIUS)

    def _show_lanelets(self, ids):
        """Details and highlight of the lanelets ids, with the issues on them"""
        changes = [i for i, c in enumerate(self.changes) if set(c.props.get("ids", {}).get("lanelet", [])) & set(ids)]
        count = Counter(self.changes[i].status for i in changes)
        summary = ", ".join(f"{count[s]} {STATUS_NAMES[s].lower()}" for s in STATUSES if count[s])
        self._set_details([(f"lanelet {', '.join(ids)}", "title"),
                           (summary if changes else "no issue before nor after", "muted")] + self._lines(changes))
        self._highlight(changes, ids)
