"""
Heatmap window (IHM): the heatmap of report_hotspots(show=True) in a Tk window, opened after the report by
utils.heatmap.show_windows() (requires tkinter and a display); look and map navigation of utils/ihm.py:
  - header: map and time of the report; status bar: mouse and keyboard shortcuts
  - map (left): the same drawing as the saved png. Drag to pan (the drawn map is moved while dragging, redrawn when
    the mouse stops or is released), mouse wheel to zoom around the cursor; toolbar: zoom to a rectangle, back /
    forward, home (whole map), save the view, coordinates and lanelet under the cursor. The map keeps a 1:1 scale and
    always fills its area, it is never stretched, and the legend and color scale, in the side panel, never move over
    it. Resizing the window keeps the whole map (or the selection the map went to) in view; once panned / zoomed by
    hand, it keeps the scale and center instead, showing more or less of the map around it
  - side panel (right): numbers (issues, expected true issues, hotspots, ...), legend (color scale, and the layers:
    click one to show / hide it), go to a lanelet by id, list of the hotspots and of the issues of each check (click,
    or ↑ / ↓ to step through them: the map goes to the selection)
  - details (far right): the lines of the report of the selection, selectable and copyable, in a column of the whole
    height that opens when something is selected and closes when the selection is cleared (or with its ✕)
  - click on the map: an issue point (within CLICK_PIXELS pixels) is selected in the list, the view stays; a lanelet
    shows its id and its issues; empty space clears the selection (also Escape)
The lanelets of the selection are outlined in orange and its issue points circled. Light theme with the surfaces and
ink of the charts (as in ext/altitude/script/_plot.py), the accent is the first color of the heat scale.
"""

import tkinter as tk
from tkinter import ttk

import numpy as np
from matplotlib.cm import ScalarMappable
from matplotlib.figure import Figure

from .heatmap import color_scale, draw_layers, hotspot_text, scale_label
from .ihm import (BG, BORDER, CARD, HOVER, INK, INK_2, MARGINS, MUTED, PANEL_WIDTH, MapWindow,  # noqa: F401
                  count_text)

FOLDED_BELOW = 850           # the legend is folded at first when the window is less high than this (pixels)
ICON_SIZE = (22, 16)         # legend icons of the layers (pixels)
KEYS = (("Drag", "pan"), ("Wheel", "zoom"), ("Click", "issue / lanelet details"), ("↑ ↓", "next in the list"),
        ("Esc", "clear"))
NO_SELECTION = "Select a hotspot or an issue in the list, or click on the map"


class HeatmapWindow(MapWindow):
    """The heatmap window of h (utils.heatmap.Heatmap) in the Tk main window root"""

    no_selection = NO_SELECTION

    def __init__(self, root, h):
        self.h = h
        super().__init__(root, f"MapChecker heatmap: {h.map_name}")
        self.set_lanelets(h.lanelets, h.extent)
        self._build_header("issue heatmap", h.map_name, f"report {h.stamp}")
        left, panel = self._main_area(KEYS)
        width, height = self.size
        self._build_map(left, (width - PANEL_WIDTH - 40, height - 130))
        self._build_panel(panel, fold_legend=height < FOLDED_BELOW)

    # ---- look

    def _icon(self, layer, faded=False):
        """Legend icon of layer, drawn like the layer; faded: layer hidden"""
        fig = Figure(figsize=(ICON_SIZE[0] / 100, ICON_SIZE[1] / 100), dpi=100)
        fig.patch.set_facecolor(CARD)
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set_axis_off()
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        alpha = 0.25 if faded else 1.0
        if layer.symbol is None:
            ax.imshow(np.linspace(0, 1, 64)[None], cmap=color_scale(self.h)[1], aspect="auto", alpha=alpha,
                      extent=(0.08, 0.92, 0.22, 0.78))
        elif "marker" in layer.symbol:
            ax.scatter([0.5], [0.5], alpha=alpha, **layer.symbol)
        else:
            ax.plot([0.08, 0.92], [0.5, 0.5], alpha=alpha, **layer.symbol)
        return self._png_image(fig)

    def _scale_image(self, width):
        """Color scale of the density (horizontal)"""
        fig = Figure(figsize=(width / 100, 0.34), dpi=100)
        fig.patch.set_facecolor(CARD)
        cax = fig.add_axes((0.015, 0.55, 0.97, 0.4))
        bar = fig.colorbar(ScalarMappable(*color_scale(self.h)), cax=cax, orientation="horizontal")
        bar.outline.set_visible(False)
        cax.tick_params(colors=MUTED, labelsize=8, length=0, pad=2)
        return self._png_image(fig)

    # ---- map

    def _draw_map(self, ax):
        h = self.h
        self.layers = draw_layers(ax, h)
        for image in ax.get_images():
            image.mouseover = False  # the toolbar shows coordinates and lanelet, not the color under the cursor
            image.set_data(np.round(np.asarray(image.get_array()) * 255).astype(np.uint8))  # draws faster than float
        self.point_layer = np.zeros(len(h.items), dtype=int)  # layer of each issue point
        for k, layer in enumerate(self.layers):
            if layer.kind in ("check", "ext", "errors"):
                self.point_layer[[t[0] for t in layer.targets]] = k

    def _click(self, event):
        """Click on the map: an issue point (selected in the list), otherwise a lanelet, otherwise clears"""
        shown = np.array([var.get() for var in self.shown])[self.point_layer]
        hits = self._points_hit(self.h.pts, event, shown)
        if hits:
            iids = [f"issue:{i}" for i in hits]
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

    def _highlight(self, issues, ids):
        """Outlines the lanelets ids and circles the issue points issues"""
        self._highlight_at(self.h.pts[issues] if len(issues) else np.empty((0, 2)), ids)

    # ---- side panel

    def _build_panel(self, panel, fold_legend=False):
        self._build_numbers(panel).pack(fill=tk.X)
        self._build_legend(panel, fold_legend).pack(fill=tk.X, pady=(10, 0))
        self._build_search(panel).pack(fill=tk.X, pady=10)
        self._build_tree(panel).pack(fill=tk.BOTH, expand=True)  # details: in the column on the right (utils/ihm.py)

    def _numbers(self):
        """(label, value) of the number tiles"""
        h = self.h
        errors = sum(item[3].startswith("[ERROR") for item in h.items)
        numbers = [("Issues", f"{h.core.sum()}")]
        if h.weighted:
            numbers.append(("Expected true", f"{h.weights[h.core].sum():.1f}"))
        numbers.append(("Hotspots", f"{len(h.spots)}"))
        if errors:
            numbers.append(("Errors", f"{errors}"))
        if not h.core.all():
            numbers.append(("Ext checks", f"{(~h.core).sum()}"))
        if h.hidden:
            numbers.append((f"Hidden, p < {h.min_p:.2f}", f"{h.hidden}"))
        return numbers

    def _build_numbers(self, master):
        """Number tiles, at most three per row (two by two for four)"""
        frame = tk.Frame(master, background=BG)
        numbers = self._numbers()
        columns = {1: 1, 2: 2, 4: 2}.get(len(numbers), 3)
        for k, (label, value) in enumerate(numbers):
            tile = tk.Frame(frame, background=CARD, highlightthickness=1, highlightbackground=BORDER,
                            highlightcolor=BORDER)
            tile.grid(row=k // columns, column=k % columns, sticky="nsew", padx=(0 if k % columns == 0 else 8, 0),
                      pady=(0 if k < columns else 8, 0))
            self._label(tile, label, self.f_small, MUTED, anchor="w").pack(fill=tk.X, padx=10, pady=(6, 0))
            self._label(tile, value, self.f_value, anchor="w").pack(fill=tk.X, padx=10, pady=(0, 5))
        for column in range(columns):
            frame.columnconfigure(column, weight=1, uniform="tile")
        return frame

    def _build_legend(self, master, folded=False):
        """Color scale, and the layers: a click shows / hides one; a click on the title folds / unfolds it"""
        card, body = self._card(master, "Legend", "click a layer to show / hide it", folded)
        tk.Label(body, image=self._scale_image(PANEL_WIDTH - 30), background=CARD).pack(anchor="w")
        caption = self._label(body, scale_label(self.h), self.f_small, MUTED, justify="left",
                              wraplength=PANEL_WIDTH - 40)
        caption.pack(anchor="w", pady=(0, 6))
        body.bind("<Configure>", lambda event: caption.configure(wraplength=max(event.width - 4, 100)))
        self.shown, self.rows = [], []
        for k, layer in enumerate(self.layers):
            self.shown.append(tk.BooleanVar(master=self.root, value=True))
            self._layer_row(body, k, layer)
        return card

    def _layer_row(self, master, k, layer):
        if layer.kind in ("density", "aoi"):
            name, count = ("Issue density" if layer.kind == "density" else "AOI"), ""
        elif layer.kind == "hotspots":
            name, count = "Hotspots", f"{len(layer.targets)}"
        else:
            name, count = layer.label.split(" (")[0], f"{len(layer.targets)}"
        row = tk.Frame(master, background=CARD, cursor="hand2")
        row.pack(fill=tk.X)
        images = (self._icon(layer), self._icon(layer, faded=True))
        icon = tk.Label(row, image=images[0], background=CARD)
        icon.pack(side=tk.LEFT, padx=(4, 8), pady=2)
        texts = [self._label(row, name)]
        texts[0].pack(side=tk.LEFT)
        if layer.kind == "ext":
            texts.append(self._label(row, "ext", self.f_small, MUTED))
            texts[1].pack(side=tk.LEFT, padx=(6, 0))
        number = self._label(row, count, foreground=INK_2)
        number.pack(side=tk.RIGHT, padx=(0, 6))
        widgets = [row, icon, *texts, number]
        for widget in widgets:
            widget.bind("<Button-1>", lambda event: self._flip(k))
            widget.bind("<Enter>", lambda event: self._hover(k, True))
            widget.bind("<Leave>", lambda event: self._hover(k, False))
        self.rows.append((widgets, icon, images, texts, number))

    def _hover(self, k, on):
        for widget in self.rows[k][0]:
            widget.configure(background=HOVER if on else CARD)

    def _flip(self, k):
        self.shown[k].set(not self.shown[k].get())
        self._toggle(k)

    def _toggle(self, k):
        """Shows / hides layer k as self.shown[k]"""
        shown = self.shown[k].get()
        for artist in self.layers[k].artists:
            artist.set_visible(shown)
        _, icon, images, texts, number = self.rows[k]
        icon.configure(image=images[0] if shown else images[1])
        texts[0].configure(foreground=INK if shown else MUTED)
        number.configure(foreground=INK_2 if shown else MUTED)
        self.canvas.draw_idle()

    def _build_tree(self, master):
        """List: hotspots, ERRORs, then the issues of each check in the order of the output"""
        h = self.h
        card, body = self._card(master, "Hotspots and issues", "↑ ↓ to step")
        self.tree = tree = ttk.Treeview(body, columns=("p",), selectmode="extended", show="tree", height=8)
        tree.column("#0", width=200, minwidth=120, stretch=True)
        tree.column("p", width=56, minwidth=56, stretch=False, anchor="e")
        tree.tag_configure("group", font=self.f_bold)
        self._scrollbar(body, tree)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        order = {"hotspots": 0, "errors": 1}
        for k in sorted(range(len(self.layers)), key=lambda k: order.get(self.layers[k].kind, 2)):
            layer = self.layers[k]
            if not layer.targets:
                continue
            icon = self.rows[k][2][0]
            if layer.kind == "hotspots":
                tree.insert("", "end", f"layer:{k}", text=f" Hotspots ({len(h.spots)})", image=icon, open=True,
                            tags=("group",))
                for rank, members in enumerate(h.spots):
                    size = count_text(len(members), "issue") + (f" · p-weighted {h.weights[members].sum():.1f}"
                                                            if h.weighted else "")
                    tree.insert(f"layer:{k}", "end", f"spot:{rank}", text=f"#{rank + 1}   {size}")
                continue
            tree.insert("", "end", f"layer:{k}", text=f" {layer.label}", image=icon, open=layer.kind != "ext",
                        tags=("group",))
            for (i,) in layer.targets:
                _, _, p, line = h.items[i]
                text = line.split("] ", 1)[-1].split(" | ", 1)[0]
                tree.insert(f"layer:{k}", "end", f"issue:{i}", text=text, values=("" if p is None else f"p {p:.2f}",))
        tree.bind("<<TreeviewSelect>>", self._on_select)
        tree.focus_set()
        return card

    def _lines(self, issues):
        """Lines of the report of the issues: the [WARNING ...] / [ERROR ...] prefix in the color of its status"""
        return [self._report_line(self.h.items[i][3]) for i in issues]

    # ---- selection

    def _issues_of(self, iid):
        kind, k = iid.split(":")
        if kind == "issue":
            return [int(k)]
        if kind == "spot":
            return [int(i) for i in self.h.spots[int(k)]]
        return [i for target in self.layers[int(k)].targets for i in target]

    def _show_selection(self, iids, move):
        """Details and highlight of the list items iids; move: the map goes to them"""
        h = self.h
        if not iids:
            self._highlight([], [])
            self._set_details([(NO_SELECTION, "muted")], show=False)
            return
        issues = sorted({i for iid in iids for i in self._issues_of(iid)})
        ids = sorted({lid for i in issues for lid in h.items[i][1]}, key=int)
        if len(iids) == 1 and iids[0].startswith("spot:"):
            rank = int(iids[0].split(":")[1])
            head = [(f"Hotspot #{rank + 1}", "title"),
                    (hotspot_text(h.pts, h.items, h.weights, h.weighted, h.spots[rank]), "muted")]
        elif len(iids) == 1 and iids[0].startswith("layer:"):
            head = [(self.tree.item(iids[0], "text").strip(), "title")]
        elif len(issues) == 1:
            category, _, p, _ = h.items[issues[0]]
            head = [(category + ("" if p is None else f"  ·  p = {p:.2f}"), "title"),
                    (f"lanelet {' / '.join(h.items[issues[0]][1]) or '-'}", "muted")]
        else:
            head = [(f"{len(issues)} issues", "title"), (f"lanelets: {' '.join(ids) or '-'}", "muted")]
        self._set_details(head + self._lines(issues))
        self._highlight(issues, ids)
        if move:
            self._goto(h.pts[issues], h.radius, 1.5 * h.radius)

    def _show_lanelets(self, ids):
        """Details and highlight of the lanelets ids, with the issues on them"""
        issues = [i for i, item in enumerate(self.h.items) if set(item[1]) & set(ids)]
        self._set_details([(f"lanelet {', '.join(ids)}", "title"),
                           (count_text(len(issues), "issue") + " on the map" if issues else "no issue on the map",
                            "muted")] + self._lines(issues))
        self._highlight(issues, ids)
