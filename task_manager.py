#!/usr/bin/env python3
"""Deb Task Manager - a Windows Task Manager style system monitor for Debian.

Tabs: Processes (with End Task), Performance (CPU/RAM graph and bars),
System (OS, kernel, uptime).
"""

import os
import platform
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import psutil  # noqa: E402

REFRESH_PROCESSES_MS = 2000
REFRESH_PERFORMANCE_MS = 1000
HISTORY_POINTS = 120


class PerfGraph(Gtk.DrawingArea):
    """Simple scrolling line graph for CPU history."""

    def __init__(self):
        super().__init__()
        self.data = [0.0] * HISTORY_POINTS
        self.set_size_request(-1, 90)
        self.connect("draw", self.on_draw)

    def push(self, value):
        self.data.pop(0)
        self.data.append(max(0.0, min(100.0, value)))
        self.queue_draw()

    def on_draw(self, widget, cr):
        alloc = widget.get_allocation()
        w, h = alloc.width, alloc.height
        cr.set_source_rgb(0.94, 0.94, 0.94)
        cr.rectangle(0, 0, w, h)
        cr.fill()
        cr.set_source_rgb(0.82, 0.82, 0.82)
        cr.set_line_width(1)
        for frac in (0.25, 0.5, 0.75):
            y = h - frac * h
            cr.move_to(0, y)
            cr.line_to(w, y)
            cr.stroke()
        cr.set_source_rgb(0.20, 0.46, 0.78)
        cr.set_line_width(1.6)
        n = len(self.data)
        for i, v in enumerate(self.data):
            x = i * w / (n - 1)
            y = h - (v / 100.0) * h
            if i == 0:
                cr.move_to(x, y)
            else:
                cr.line_to(x, y)
        cr.stroke()
        return False


class DebTaskManager(Gtk.Window):
    def __init__(self):
        super().__init__(title="Deb Task Manager")
        self.set_default_size(820, 560)
        self.connect("destroy", Gtk.main_quit)

        # Prime per-process CPU counters so the first sample is meaningful.
        for p in psutil.process_iter():
            try:
                p.cpu_percent(interval=None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        self.notebook = Gtk.Notebook()
        self.add(self.notebook)

        self.build_processes_tab()
        self.build_performance_tab()
        self.build_system_tab()

        GLib.timeout_add(REFRESH_PROCESSES_MS, self.refresh_processes)
        GLib.timeout_add(REFRESH_PERFORMANCE_MS, self.refresh_performance)
        self.refresh_processes()
        self.refresh_performance()

    # ---------- Processes tab ----------

    def build_processes_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                      border_width=8)
        self.notebook.append_page(box, Gtk.Label(label="Processes"))

        self.proc_store = Gtk.ListStore(str, int, str, float, float)
        self.proc_tree = Gtk.TreeView(model=self.proc_store)
        self.proc_tree.get_selection().set_mode(Gtk.SelectionMode.SINGLE)

        renderer = Gtk.CellRendererText()
        columns = [
            ("Process name", 0),
            ("PID", 1),
            ("User", 2),
            ("CPU %", 3),
            ("Memory (MB)", 4),
        ]
        for title, idx in columns:
            col = Gtk.TreeViewColumn(title, renderer, text=idx)
            col.set_resizable(True)
            col.set_sort_column_id(idx)
            self.proc_tree.append_column(col)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.add(self.proc_tree)
        box.pack_start(scroll, True, True, 0)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        box.pack_start(controls, False, False, 0)

        self.count_label = Gtk.Label(label="")
        controls.pack_start(self.count_label, False, False, 0)

        end_btn = Gtk.Button(label="End Task")
        end_btn.connect("clicked", self.on_end_task)
        controls.pack_end(end_btn, False, False, 0)

    def refresh_processes(self):
        selected_pid = self.selected_pid()
        self.proc_store.clear()
        rows = []
        for p in psutil.process_iter(["pid", "name", "username",
                                      "memory_info"]):
            try:
                info = p.info
                cpu = p.cpu_percent(interval=None)
                mem_mb = info["memory_info"].rss / (1024 * 1024)
                rows.append((info["name"] or "?", info["pid"],
                             info["username"] or "?", cpu, mem_mb))
            except (psutil.NoSuchProcess, psutil.AccessDenied,
                    psutil.ZombieProcess):
                continue
        rows.sort(key=lambda r: r[3], reverse=True)
        for row in rows:
            self.proc_store.append(list(row))
        self.count_label.set_text("%d processes" % len(rows))

        if selected_pid is not None:
            for r in self.proc_store:
                if r[1] == selected_pid:
                    self.proc_tree.get_selection().select_iter(r.iter)
                    break
        return True

    def selected_pid(self):
        model, treeiter = self.proc_tree.get_selection().get_selected()
        if treeiter is not None:
            return model[treeiter][1]
        return None

    def on_end_task(self, button):
        pid = self.selected_pid()
        if pid is None:
            return
        dialog = Gtk.MessageDialog(
            transient_for=self, flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text="End process %d?" % pid)
        dialog.format_secondary_text(
            "The process will be terminated. Unsaved data may be lost.")
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.YES:
            return
        try:
            psutil.Process(pid).terminate()
        except psutil.NoSuchProcess:
            pass
        except psutil.AccessDenied:
            err = Gtk.MessageDialog(
                transient_for=self, flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.OK,
                text="Access denied")
            err.format_secondary_text(
                "Run the program with elevated privileges (sudo) to kill "
                "processes of other users.")
            err.run()
            err.destroy()
        self.refresh_processes()

    # ---------- Performance tab ----------

    def build_performance_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                      border_width=12)
        self.notebook.append_page(box, Gtk.Label(label="Performance"))

        self.cpu_graph = PerfGraph()
        frame = Gtk.Frame(label="CPU history (%)")
        frame.add(self.cpu_graph)
        box.pack_start(frame, False, False, 0)

        cores_grid = Gtk.FlowBox()
        cores_grid.set_min_children_per_line(4)
        cores_grid.set_max_children_per_line(8)
        cores_grid.set_selection_mode(Gtk.SelectionMode.NONE)
        self.core_bars = []
        for i in range(psutil.cpu_count(logical=True) or 1):
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            cell.set_margin_top(3)
            cell.set_margin_bottom(3)
            cell.set_margin_start(3)
            cell.set_margin_end(3)
            cell.pack_start(Gtk.Label(label="Core %d" % i), False, False, 0)
            bar = Gtk.ProgressBar()
            bar.set_size_request(120, 14)
            cell.pack_start(bar, False, False, 0)
            cores_grid.add(cell)
            self.core_bars.append(bar)
        frame = Gtk.Frame(label="Per-core usage")
        frame.add(cores_grid)
        box.pack_start(frame, False, False, 0)

        self.mem_bar = Gtk.ProgressBar()
        self.mem_label = Gtk.Label(label="Memory")
        box.pack_start(self.mem_label, False, False, 0)
        box.pack_start(self.mem_bar, False, False, 0)

        self.swap_bar = Gtk.ProgressBar()
        self.swap_label = Gtk.Label(label="Swap")
        box.pack_start(self.swap_label, False, False, 0)
        box.pack_start(self.swap_bar, False, False, 0)

    def refresh_performance(self):
        per_core = psutil.cpu_percent(interval=None, percpu=True)
        for bar, value in zip(self.core_bars, per_core):
            bar.set_fraction(value / 100.0)
        if per_core:
            self.cpu_graph.push(sum(per_core) / len(per_core))

        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        self.mem_bar.set_fraction(mem.percent / 100.0)
        self.mem_label.set_text("Memory: %.1f%% used (%s / %s)" % (
            mem.percent, fmt_bytes(mem.used), fmt_bytes(mem.total)))
        self.swap_bar.set_fraction(swap.percent / 100.0)
        self.swap_label.set_text("Swap: %.1f%% used (%s / %s)" % (
            swap.percent, fmt_bytes(swap.used), fmt_bytes(swap.total)))
        return True

    # ---------- System tab ----------

    def build_system_tab(self):
        box = Gtk.Grid(column_spacing=16, row_spacing=6, border_width=12)
        self.notebook.append_page(box, Gtk.Label(label="System"))

        self.system_labels = {}
        keys = ("Host", "Distribution", "Kernel", "Uptime",
                "Desktop environment", "CPU", "Memory")
        for row, key in enumerate(keys):
            name = Gtk.Label(label=key, xalign=0)
            value = Gtk.Label(label="-", xalign=0)
            value.set_hexpand(True)
            box.attach(name, 0, row, 1, 1)
            box.attach(value, 1, row, 1, 1)
            self.system_labels[key] = value
        self.refresh_system()

    def refresh_system(self):
        try:
            import distro
            dist = "%s %s" % (distro.name(), distro.version())
        except ImportError:
            dist = ""
        if not dist:
            os_release = "/etc/os-release"
            if os.path.exists(os_release):
                vals = {}
                with open(os_release, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        if "=" in line:
                            k, v = line.rstrip().split("=", 1)
                            vals[k] = v.strip('"')
                dist = "%s %s" % (vals.get("NAME", ""),
                                  vals.get("VERSION_ID", ""))
        if not dist:
            dist = "Linux"

        uptime = time.time() - psutil.boot_time()
        de = os.environ.get("XDG_CURRENT_DESKTOP") or \
            os.environ.get("DESKTOP_SESSION") or "unknown"
        mem = psutil.virtual_memory()
        self.system_labels["Host"].set_text(platform.node() or "-")
        self.system_labels["Distribution"].set_text(dist)
        self.system_labels["Kernel"].set_text(platform.release())
        self.system_labels["Uptime"].set_text(
            "%d h %d min" % (uptime // 3600, (uptime % 3600) // 60))
        self.system_labels["Desktop environment"].set_text(de)
        self.system_labels["CPU"].set_text(platform.processor() or
                                           platform.machine())
        self.system_labels["Memory"].set_text(
            "%s / %s" % (fmt_bytes(mem.used), fmt_bytes(mem.total)))


def fmt_bytes(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return "%.1f %s" % (n, unit)
        n /= 1024.0
    return "%.1f PB" % n


def main():
    app = DebTaskManager()
    app.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
