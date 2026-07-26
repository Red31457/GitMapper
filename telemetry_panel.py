# telemetry_panel.py
# the main dashboard panel. rewrote this like 3 times tbh
# first version had gradient bars which looked sick but made the whole app freeze
# second version had a scrollable process list which i scrapped bc the scroll math
# was cooked and i couldnt figure it out
# this is version 3, clean borders, segoe ui, scales with screen height
# good enough, shipping it

import tkinter as tk
import tkinter.font as tkFont

import sandbox_config
from animation_engine import StateLerpEngine


_PAD = 20  # dont mess with this or literally everything shifts

# debug flag - kept flipping this on/off while i was building the layout
# probably should remove it but it doesnt hurt anything
_LAYOUT_DEBUG = False


class TelemetryDashboardPanel:
    def __init__(self, parent, x, y, w, h, lerp_engine=None):
        self.parent = parent
        self.x = x
        self.y = y
        self.w = w
        self.h = h

        self.lerp = lerp_engine if lerp_engine else StateLerpEngine()

        self.canvas = tk.Canvas(
            parent,
            width=w,
            height=h,
            bg=sandbox_config.BG_COLOR,
            highlightthickness=0,
        )

        # font stack - Segoe UI Semibold everywhere, its the cleanest windows font
        self.f_title  = tkFont.Font(family="Segoe UI Semibold", size=11, weight="bold")
        self.f_label  = tkFont.Font(family="Segoe UI",          size=9)
        self.f_bold   = tkFont.Font(family="Segoe UI Semibold", size=9,  weight="bold")
        self.f_mono   = tkFont.Font(family="Consolas",          size=9)
        self.f_tiny   = tkFont.Font(family="Segoe UI",          size=8)
        self.f_badge  = tkFont.Font(family="Segoe UI Semibold", size=8,  weight="bold")

        # metric tracking list - just a flat list bc i didnt want to deal with
        # a nested dict structure. yes its slower to search but its like 3 items
        # so who cares honestly
        self.metrics = [
            {"id": "mem",         "current": 0.0, "target": 0.0},
            {"id": "cpu (total)", "current": 0.0, "target": 0.0},
            {"id": "proc_count",  "current": 0.0, "target": 0.0},
        ]
        self.processList   = []     # renamed from process_list at some point, oops
        self.process_list  = self.processList  # keeping old name alive so i dont break stuff
        self.containerAlive = False
        self.susFlag        = False
        self.memLimitMb     = 128.0  # used to be mem_limit_mb, changed naming midway
        self.mem_limit_mb   = self.memLimitMb  # alias bc update_stats still uses old name

        self.tagColorCurrent = sandbox_config.DIM_COLOR
        self.tagColorTarget  = sandbox_config.DIM_COLOR

        # slider values 0..1
        self.cpu_pct     = 0.5
        self.mem_pct     = 0.05
        self.disk_pct    = 0.05
        self.readonly_FS = False

        # which slider the mouse is currently on
        self.activeSlider    = None
        self.active_slider   = None  # TODO: consolidate these two, they should be one var
        self.applyBtnHover   = False
        self.openBtnHover    = False

        self.on_apply_config_callback  = None
        self.on_open_terminal_callback = None

        self.AlertLogs = []  # list of alert dicts {msg, is_warn}

        # compute layout from height so everything scales
        self._layout = {}
        self._compute_layout()

        self.canvas.bind("<Button-1>",        self.handle_mouse_click)
        self.canvas.bind("<B1-Motion>",       self.handle_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.handle_mouse_release)
        self.canvas.bind("<Motion>",          self.handle_mouse_hover)

        self.append_alert("dashboard ready. container offline.", is_warn=False)

    # dynamic layout engine that scales heights and gaps proportionally
    def _compute_layout(self):
        w  = self.w
        h  = self.h
        p  = _PAD

        # dynamic scale multiplier derived from design target height (680px)
        scale = max(0.75, min(1.2, h / 680.0))

        tag_y = 14
        badge_h = 24

        alerts_y = tag_y + badge_h + int(12 * scale)
        alerts_h = max(60, int(h * 0.12))
        alerts_box_bottom = alerts_y + 16 + alerts_h

        stats_y = alerts_box_bottom + int(12 * scale)
        mem_y = stats_y + 14
        cpu_y = mem_y + int(32 * scale)
        proc_y = cpu_y + int(32 * scale)

        proc_h = max(24, int(h * 0.08))
        proc_bottom = proc_y + 12 + proc_h

        sep_y = proc_bottom + int(6 * scale)

        sliders_y = sep_y + int(12 * scale)
        cpu_sl_y  = sliders_y + int(18 * scale)
        mem_sl_y  = cpu_sl_y + int(32 * scale)
        disk_sl_y = mem_sl_y + int(32 * scale)
        ro_y      = disk_sl_y + int(32 * scale)

        btn_h = 32
        ps_y = h - btn_h - int(14 * scale)
        apply_y = ps_y - btn_h - int(10 * scale)

        # slider track x bounds
        sl_label_w  = 110
        sl_start_x  = p + sl_label_w
        sl_end_x    = w - p
        sl_track_w  = sl_end_x - sl_start_x

        self._layout = {
            "p":           p,
            "tag_y":       tag_y,
            "alerts_y":    alerts_y,
            "alerts_h":    alerts_h,
            "mem_y":       mem_y,
            "cpu_y":       cpu_y,
            "proc_y":      proc_y,
            "sep_y":       sep_y,
            "sliders_y":   sliders_y,
            "cpu_sl_y":    cpu_sl_y,
            "mem_sl_y":    mem_sl_y,
            "disk_sl_y":   disk_sl_y,
            "ro_y":        ro_y,
            "apply_y":     apply_y,
            "ps_y":        ps_y,
            "sl_start_x":  sl_start_x,
            "sl_end_x":    sl_end_x,
            "sl_track_w":  sl_track_w,
            "btn_x0":      p,
            "btn_x1":      w - p,
            "btn_h":       btn_h,
        }

    def pack(self, **kwargs):  self.canvas.pack(**kwargs)
    def place(self, **kwargs): self.canvas.place(**kwargs)

    def append_alert(self, message, is_warn=False):
        print("[alert]", message)  # left this in, useful for debugging
        self.AlertLogs.append({"msg": message, "is_warn": is_warn})
        # trim if we went over limit
        while len(self.AlertLogs) > 6:
            self.AlertLogs.pop(0)
        self.redraw()

    def get_chosen_configs(self):
        # convert slider 0..1 values to actual resource amounts
        ramGb    = self.mem_pct  * 10.0
        diskGb   = self.disk_pct * 300.0
        mem_mb   = int(max(64,  ramGb  * 1024))
        diskMb   = int(max(100, diskGb * 1024))

        # cpu_pct 0..1 maps to fraction of one core, keep a hard floor of 5%
        # so the container doesnt completely starve
        cpuVal = self.cpu_pct
        if cpuVal < 0.05:
            cpuVal = 0.05

        return {
            "cpu_limit":            cpuVal,
            "cpu_limit (per core)": cpuVal,
            "mem_limit":  str(mem_mb)  + "m",
            "disk_limit": str(diskMb)  + "m",
            "read_only":  self.readonly_FS,
        }

    def _find_metric(self, mid):
        # manual scan bc the metrics list is tiny, not worth importing bisect or anything
        # tried doing a dict keyed by id but then i'd have to refactor how tick() works
        # and i didnt want to touch tick(). this works.
        foundMetric = None
        for idx in range(len(self.metrics)):
            m = self.metrics[idx]
            m_id = m["id"]
            if mid == "cpu":
                if "cpu" in m_id:
                    foundMetric = m
                    break
            elif mid == "cpu (total)":
                if "cpu" in m_id:
                    foundMetric = m
                    break
            elif mid == "mem":
                if m_id == "mem":
                    foundMetric = m
                    break
            elif mid == "proc_count":
                if m_id == "proc_count":
                    foundMetric = m
                    break
            else:
                # fallback for anything else, just do a direct id match
                if m_id == mid:
                    foundMetric = m
                    break
        return foundMetric

    def update_stats(self, stats_dict):
        # update memory metric
        memMetric = self._find_metric("mem")
        if memMetric:
            used_mb = stats_dict.get("mem_used_mb", 0.0)
            limitMb = stats_dict.get("mem_limit_mb", 128.0)
            if limitMb <= 0:
                limitMb = 0.001  # avoid div by zero, shouldnt happen but just in case
            self.mem_limit_mb = limitMb
            self.memLimitMb   = limitMb  # keep both in sync, i know its dumb
            memMetric["target"] = (used_mb / limitMb) * 100.0
        else:
            print("warn: could not find mem metric, something is off")

        # update cpu metric
        cpuMetric = self._find_metric("cpu")
        if cpuMetric:
            cpuPercentVal = stats_dict.get("cpu_percent", 0.0)
            cpuMetric["target"] = cpuPercentVal
        else:
            # this happens if the container just started, not a big deal
            pass

    def update_processes(self, proc_list):
        self.processList  = proc_list
        self.process_list = proc_list  # keep alias updated
        proc_count_metric = self._find_metric("proc_count")
        if proc_count_metric is not None:
            proc_count_metric["target"] = float(len(proc_list))
        self.containerAlive = True

    def set_sus_flag(self, v):
        self.susFlag = v
        # TODO: maybe trigger a flash animation here at some point

    def tick(self):
        # step all metrics one frame toward their targets
        for i in range(len(self.metrics)):
            m = self.metrics[i]
            m["current"] = self.lerp.lerp_value(m["current"], m["target"], speed=0.12)

        tc = self._tag_color()
        self.tagColorTarget  = tc
        self.tagColorCurrent = self.lerp.lerp_color(self.tagColorCurrent, tc, speed=0.18)
        self.redraw()

    def _tag_color(self):
        if not self.containerAlive:
            return sandbox_config.DIM_COLOR
        if self.susFlag:
            return sandbox_config.WARN_COLOR
        # check if things are spicy
        cpuMetric = self._find_metric("cpu")
        memMetric = self._find_metric("mem")
        cpu_v = 0.0
        mem_v = 0.0
        if cpuMetric is not None:
            cpu_v = cpuMetric["current"]
        if memMetric is not None:
            mem_v = memMetric["current"]
        if cpu_v > 80:
            return sandbox_config.WARN_COLOR
        elif mem_v > 90:
            return sandbox_config.WARN_COLOR
        else:
            return sandbox_config.ACCENT

    def _tag_text(self):
        # three states: offline, danger, or secure
        if not self.containerAlive:
            return "OFFLINE"
        elif self.susFlag:
            return "DANGER"
        else:
            return "SECURE"


    # drawing stuff below, its a lot of canvas calls but its not that bad once
    # you get used to how tkinter canvas works
    # basically everything is coordinates + colors, no css or anything nice like that
    # kinda miss html ngl
    def redraw(self):
        self.canvas.delete("all")
        L = self._layout

        # solid background
        self.canvas.create_rectangle(
            0, 0, self.w, self.h,
            fill=sandbox_config.BG_COLOR, outline="",
        )

        self._draw_header(L["tag_y"])
        self._draw_alerts(L["alerts_y"], L["alerts_h"])
        self._draw_stats_section(L["mem_y"], L["cpu_y"], L["proc_y"])
        self._draw_divider(L["sep_y"])
        self._draw_constraints(L)
        self._draw_apply_btn(L["apply_y"])
        self._draw_ps_btn(L["ps_y"])



    def _draw_header(self, y):
        tc   = self.tagColorCurrent
        txt  = self._tag_text()
        p    = _PAD

        # badge pill
        bw = 90
        bh = 26
        self.canvas.create_rectangle(
            p, y, p + bw, y + bh,
            fill=tc, outline="",
        )
        self.canvas.create_text(
            p + bw // 2, y + bh // 2,
            text=txt,
            fill="#0d0d0d",
            font=self.f_badge,
            anchor="center",
        )

        # right side title
        self.canvas.create_text(
            p + bw + 12, y + bh // 2,
            text="VeloSandbox",
            fill=sandbox_config.TEXT_COLOR,
            font=self.f_title,
            anchor="w",
        )
        self.canvas.create_text(
            self.w - p, y + bh // 2,
            text="container dashboard",
            fill=sandbox_config.DIM_COLOR,
            font=self.f_tiny,
            anchor="e",
        )

    def _draw_alerts(self, y, box_h):
        p   = _PAD
        box_w = self.w - p * 2

        # section label
        self.canvas.create_text(
            p, y,
            text="ALERTS",
            fill=sandbox_config.DIM_COLOR,
            font=self.f_badge,
            anchor="nw",
        )

        # card box
        card_y = y + 16
        self._card(p, card_y, p + box_w, card_y + box_h)

        iy = card_y + 8
        if not self.AlertLogs:
            self.canvas.create_text(p + 8, iy, text="no events", fill=sandbox_config.DIM_COLOR,
                                    font=self.f_mono, anchor="nw")
        else:
            row_h = max(14, (box_h - 10) // max(1, len(self.AlertLogs)))
            row_h = min(row_h, 17)
            for a in self.AlertLogs:
                if iy + 14 > card_y + box_h:
                    break
                prefix = "! " if a["is_warn"] else "· "
                color  = sandbox_config.WARN_COLOR if a["is_warn"] else sandbox_config.DIM_COLOR
                msg    = (a["msg"][:52] + "…") if len(a["msg"]) > 54 else a["msg"]
                self.canvas.create_text(
                    p + 8, iy,
                    text=prefix + msg,
                    fill=color,
                    font=self.f_mono,
                    anchor="nw",
                )
                iy += row_h

    def _draw_stats_section(self, mem_y, cpu_y, proc_y):
        p = _PAD
        w = self.w - p * 2

        self.canvas.create_text(p, mem_y - 16, text="LIVE STATS",
                                fill=sandbox_config.DIM_COLOR, font=self.f_badge, anchor="nw")

        # memory bar
        mm  = self._find_metric("mem")
        mp  = max(0.0, min(100.0, mm["current"] if mm else 0.0))
        used = (mp / 100.0) * self.mem_limit_mb
        self._draw_stat_bar(
            mem_y,
            "MEM  %.0f / %.0f MB" % (used, self.mem_limit_mb),
            mp, sandbox_config.ACCENT
        )

        # cpu bar
        cm  = self._find_metric("cpu")
        cp  = max(0.0, min(100.0, cm["current"] if cm else 0.0))
        bar_c = sandbox_config.WARN_COLOR if cp > 80 else sandbox_config.ACCENT
        self._draw_stat_bar(cpu_y, "CPU  %.1f%%" % cp, cp, bar_c)

        # processes list
        self.canvas.create_text(p, proc_y, text="PROCESSES",
                                fill=sandbox_config.DIM_COLOR, font=self.f_badge, anchor="nw")
        ry = proc_y + 14
        shown = 0
        for pr in self.process_list:
            if shown >= 3: break
            if isinstance(pr, dict):
                pid, cmd = str(pr.get("pid","?")), pr.get("cmd","unknown")
            elif isinstance(pr, (list,tuple)) and len(pr) >= 2:
                pid, cmd = str(pr[0]), str(pr[1])
            else:
                pid, cmd = "?", str(pr)
            cmd = cmd[:28] + ".." if len(cmd) > 30 else cmd
            self.canvas.create_text(
                p, ry,
                text="%s  %s" % (pid.rjust(5), cmd),
                fill=sandbox_config.DIM_COLOR,
                font=self.f_mono, anchor="nw",
            )
            ry += 14
            shown += 1
        if shown == 0:
            self.canvas.create_text(p, ry, text="none (container offline?)",
                                    fill=sandbox_config.BORDER_COLOR, font=self.f_mono, anchor="nw")

    def _draw_stat_bar(self, y, label, pct, fill_color):
        p     = _PAD
        bar_w = self.w - p * 2
        bar_h = 10

        self.canvas.create_text(p, y, text=label,
                                fill=sandbox_config.TEXT_COLOR, font=self.f_label, anchor="nw")

        by = y + 16
        # track
        self.canvas.create_rectangle(
            p, by, p + bar_w, by + bar_h,
            fill=sandbox_config.PANEL_COLOR, outline=sandbox_config.BORDER_COLOR,
        )
        # fill - SOLID color, no gradient
        fw = max(0, bar_w * (pct / 100.0))
        if fw > 1:
            self.canvas.create_rectangle(
                p, by, p + fw, by + bar_h,
                fill=fill_color, outline="",
            )

    def _draw_divider(self, y):
        self.canvas.create_line(
            _PAD, y, self.w - _PAD, y,
            fill=sandbox_config.BORDER_COLOR, width=1,
        )

    def _draw_constraints(self, L):
        p = _PAD
        y = L["sliders_y"]

        self.canvas.create_text(p, y, text="RESOURCE CONSTRAINTS",
                                fill=sandbox_config.DIM_COLOR, font=self.f_badge, anchor="nw")

        self._draw_slider_row("CPU",      L["cpu_sl_y"],  self.cpu_pct,  scale=100.0, unit="%",  L=L)
        self._draw_slider_row("Memory",   L["mem_sl_y"],  self.mem_pct,  scale=10.0,  unit=" GB", L=L)
        self._draw_slider_row("Storage",  L["disk_sl_y"], self.disk_pct, scale=300.0, unit=" GB", L=L)

        # read-only toggle
        ry = L["ro_y"]
        bx = p
        bs = 16
        self.canvas.create_rectangle(
            bx, ry, bx + bs, ry + bs,
            fill=sandbox_config.PANEL_COLOR,
            outline=sandbox_config.ACCENT if self.readonly_FS else sandbox_config.BORDER_COLOR,
            width=2,
        )
        if self.readonly_FS:
            pad = 3
            self.canvas.create_rectangle(
                bx + pad, ry + pad, bx + bs - pad, ry + bs - pad,
                fill=sandbox_config.ACCENT, outline="",
            )
        self.canvas.create_text(
            bx + bs + 10, ry + 2,
            text="Read-only filesystem",
            fill=sandbox_config.TEXT_COLOR,
            font=self.f_label, anchor="nw",
        )

    def _draw_slider_row(self, label, y, pct, scale, unit, L):
        p   = _PAD
        sx  = L["sl_start_x"]
        ex  = L["sl_end_x"]
        tw  = L["sl_track_w"]
        ty  = y + 14    # track center y
        th  = 8         # track thickness (bold)

        # value label on left
        val_txt = "%s:  %.1f%s" % (label, pct * scale, unit)
        self.canvas.create_text(
            p, y,
            text=val_txt,
            fill=sandbox_config.TEXT_COLOR,
            font=self.f_bold,
            anchor="nw",
        )

        # track background - solid, clean, no gradients
        self.canvas.create_rectangle(
            sx, ty - th // 2,
            ex, ty + th // 2,
            fill=sandbox_config.PANEL_COLOR,
            outline=sandbox_config.BORDER_COLOR,
        )

        # filled portion - solid accent color
        cx = sx + int(pct * tw)
        if cx > sx + 1:
            self.canvas.create_rectangle(
                sx, ty - th // 2,
                cx, ty + th // 2,
                fill=sandbox_config.ACCENT,
                outline="",
            )

        # thumb - bold circle knob
        r = 9
        self.canvas.create_oval(
            cx - r, ty - r, cx + r, ty + r,
            fill=sandbox_config.ACCENT,
            outline=sandbox_config.BG_COLOR,
            width=2,
        )
        # tiny value label inside thumb
        self.canvas.create_text(
            self.w - p, y,
            text="%.0f%s" % (pct * scale, unit),
            fill=sandbox_config.DIM_COLOR,
            font=self.f_tiny,
            anchor="ne",
        )

    def _draw_apply_btn(self, y):
        L   = self._layout
        x0  = L["btn_x0"]
        x1  = L["btn_x1"]
        h   = L["btn_h"]
        bg  = sandbox_config.ACCENT     if self.applyBtnHover else sandbox_config.PANEL_COLOR
        fg  = "#0d0d0d"                 if self.applyBtnHover else sandbox_config.ACCENT
        out = sandbox_config.ACCENT
        self._card(x0, y, x1, y + h, fill=bg, outline=out, width=2)
        self.canvas.create_text((x0 + x1) // 2, y + h // 2,
                                text="RE-PROVISION SANDBOX",
                                fill=fg, font=self.f_bold, anchor="center")

    def _draw_ps_btn(self, y):
        L   = self._layout
        x0  = L["btn_x0"]
        x1  = L["btn_x1"]
        h   = L["btn_h"]
        bg  = sandbox_config.WARN_COLOR if self.openBtnHover else sandbox_config.PANEL_COLOR
        fg  = "#0d0d0d"                 if self.openBtnHover else sandbox_config.WARN_COLOR
        out = sandbox_config.WARN_COLOR
        self._card(x0, y, x1, y + h, fill=bg, outline=out, width=2)
        self.canvas.create_text((x0 + x1) // 2, y + h // 2,
                                text="OPEN POWERSHELL  →",
                                fill=fg, font=self.f_bold, anchor="center")

    def _card(self, x0, y0, x1, y1, fill=None, outline=None, width=1):
        f = fill    if fill    else sandbox_config.PANEL_COLOR
        o = outline if outline else sandbox_config.BORDER_COLOR
        self.canvas.create_rectangle(x0, y0, x1, y1, fill=f, outline=o, width=width)

    # MOUSE
    def _x_to_pct(self, x):
        L  = self._layout
        sx = L["sl_start_x"]
        tw = L["sl_track_w"]
        if tw <= 0: return 0.0
        return max(0.0, min(1.0, (x - sx) / float(tw)))

    def _hit_slider(self, x, y, sl_y):
        L  = self._layout
        ty = sl_y + 14
        return (L["sl_start_x"] - 14 <= x <= L["sl_end_x"]) and abs(y - ty) <= 14

    def handle_mouse_click(self, event):
        x, y = event.x, event.y
        L    = self._layout

        if self._hit_slider(x, y, L["cpu_sl_y"]):
            self.cpu_pct       = self._x_to_pct(x)
            self.active_slider = "cpu"
            self.redraw()
        elif self._hit_slider(x, y, L["mem_sl_y"]):
            self.mem_pct       = self._x_to_pct(x)
            self.active_slider = "mem"
            self.redraw()
        elif self._hit_slider(x, y, L["disk_sl_y"]):
            self.disk_pct      = self._x_to_pct(x)
            self.active_slider = "disk"
            self.redraw()
        elif L["ro_y"] <= y <= L["ro_y"] + 20 and _PAD <= x <= _PAD + 140:
            self.readonly_FS = not self.readonly_FS
            self.redraw()
        elif L["apply_y"] <= y <= L["apply_y"] + L["btn_h"] and L["btn_x0"] <= x <= L["btn_x1"]:
            if self.on_apply_config_callback:
                self.on_apply_config_callback()
        elif L["ps_y"] <= y <= L["ps_y"] + L["btn_h"] and L["btn_x0"] <= x <= L["btn_x1"]:
            if self.on_open_terminal_callback:
                self.on_open_terminal_callback()

    def handle_mouse_drag(self, event):
        x = event.x
        if   self.active_slider == "cpu":
            self.cpu_pct  = self._x_to_pct(x); self.redraw()
        elif self.active_slider == "mem":
            self.mem_pct  = self._x_to_pct(x); self.redraw()
        elif self.active_slider == "disk":
            self.disk_pct = self._x_to_pct(x); self.redraw()

    def handle_mouse_release(self, event):
        self.active_slider = None

    def handle_mouse_hover(self, event):
        x, y = event.x, event.y
        L    = self._layout
        pa   = self.applyBtnHover
        pp   = self.openBtnHover
        self.applyBtnHover = L["apply_y"] <= y <= L["apply_y"] + L["btn_h"] and L["btn_x0"] <= x <= L["btn_x1"]
        self.openBtnHover  = L["ps_y"]    <= y <= L["ps_y"]    + L["btn_h"] and L["btn_x0"] <= x <= L["btn_x1"]
        if pa != self.applyBtnHover or pp != self.openBtnHover:
            self.redraw()
