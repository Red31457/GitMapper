# app.py
# glues everything together. this file got... large
# started small, kept adding stuff. probably should split some of this out
# but its working and im scared to break it so leaving it as is for now
# (classic)

import os
import subprocess
import threading
import tkinter as tk
import tkinter.font as tkFont

import sandbox_config
import command_guard
from animation_engine import StateLerpEngine
from container_driver import SandboxContainerManager
from telemetry_panel import TelemetryDashboardPanel


class VeloSandboxApp:
    # big wrapper class, holds all state
    # easier than passing everything as globals, at least this way its contained

    def __init__(self):
        self.root            = None
        self.lerp_engine     = StateLerpEngine()
        self.container_mgr   = SandboxContainerManager()
        self.telemetry_panel = None
        self.frameCounter    = 0  # camelCase bc i started with that convention here
        self._first_tick_done = False

        # drag tracking for borderless window
        self._drag_start_x = 0
        self._drag_start_y = 0

    def build_window(self):
        self.root = tk.Tk()
        self.root.title("VeloSandboxGUI")
        self.root.configure(bg=sandbox_config.BG_COLOR)
        self.root.resizable(False, False)
        self.root.overrideredirect(True)  # borderless, no native chrome

        # screen size calc - 90% of height, clamp between 520 and 780
        # had it at 100% before, looked awful on my laptop with the taskbar
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        print("detected screen size:", screen_w, "x", screen_h)  # debug, useful for dpi issues
        win_w = sandbox_config.WINDOW_W
        win_h_raw = int(screen_h * 0.90)
        if win_h_raw > 780:
            winH = 780
        elif win_h_raw < 520:
            winH = 520
        else:
            winH = win_h_raw

        self._win_w = win_w
        self._win_h = winH

        # center it
        xpos = (screen_w - win_w) // 2
        ypos = (screen_h - winH) // 2
        self.root.geometry("%dx%d+%d+%d" % (win_w, winH, xpos, ypos))

        self._build_title_bar(win_w)

        bodyFrame = tk.Frame(self.root, bg=sandbox_config.BG_COLOR)
        bodyFrame.pack(side="top", fill="both", expand=True)

        titlebarH = 40
        panelH    = winH - titlebarH

        self.telemetry_panel = TelemetryDashboardPanel(
            bodyFrame, 0, 0, win_w, panelH,
            self.lerp_engine
        )
        self.telemetry_panel.canvas.pack(side="top", fill="both", expand=True)

        self.telemetry_panel.on_apply_config_callback  = self.apply_container_settings
        self.telemetry_panel.on_open_terminal_callback = self.launch_native_terminal

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_title_bar(self, win_w=None):
        # custom title bar bc we have overrideredirect=True
        # means no native window chrome, so we have to draw our own close/min buttons
        if win_w is None:
            win_w = sandbox_config.WINDOW_W
        barH  = 40
        barBg = sandbox_config.PANEL_COLOR

        titlebar = tk.Canvas(
            self.root,
            width=win_w,
            height=barH,
            bg=barBg,
            highlightthickness=0,
        )
        titlebar.pack(side="top", fill="x")

        titleFont = tkFont.Font(family="Segoe UI", size=10, weight="bold")
        titlebar.create_text(
            16, barH // 2,
            text="Sandbox dashboard",
            fill=sandbox_config.TEXT_COLOR,
            font=titleFont,
            anchor="w",
        )

        # minimize button
        # warning: iconify() doesnt work with overrideredirect windows
        # found this out the hard way after like 30 min of debugging
        # this withdraw trick is the best workaround i found on SO
        min_x   = win_w - 68
        min_tag = titlebar.create_text(
            min_x, barH // 2,
            text="—",
            fill=sandbox_config.DIM_COLOR,
            anchor="center",
        )
        def _minimize(e):
            self.root.withdraw()
            # re-show after 3 seconds... yeah its hacky, i know
            # proper solution involves ctypes win32 stuff and i dont wanna do that
            # TODO: find a real fix for this someday
            self.root.after(3000, self.root.deiconify)
        titlebar.tag_bind(min_tag, "<Button-1>", _minimize)
        titlebar.tag_bind(min_tag, "<Enter>",    lambda e: titlebar.itemconfig(min_tag, fill=sandbox_config.TEXT_COLOR))
        titlebar.tag_bind(min_tag, "<Leave>",    lambda e: titlebar.itemconfig(min_tag, fill=sandbox_config.DIM_COLOR))

        # close button
        close_x   = win_w - 24
        close_tag = titlebar.create_text(
            close_x, barH // 2,
            text="✕",
            fill=sandbox_config.DIM_COLOR,
            anchor="center",
        )
        titlebar.tag_bind(close_tag, "<Button-1>", lambda e: self.on_close())
        titlebar.tag_bind(close_tag, "<Enter>",    lambda e: titlebar.itemconfig(close_tag, fill=sandbox_config.WARN_COLOR))
        titlebar.tag_bind(close_tag, "<Leave>",    lambda e: titlebar.itemconfig(close_tag, fill=sandbox_config.DIM_COLOR))

        # drag to move the window
        titlebar.bind("<ButtonPress-1>",  self._start_drag)
        titlebar.bind("<B1-Motion>",      self._do_drag)

    def _start_drag(self, event):
        self._drag_start_x = event.x_root - self.root.winfo_x()
        self._drag_start_y = event.y_root - self.root.winfo_y()

    def _do_drag(self, event):
        new_x = event.x_root - self._drag_start_x
        new_y = event.y_root - self._drag_start_y
        self.root.geometry("+%d+%d" % (new_x, new_y))

    def apply_container_settings(self):
        self.telemetry_panel.append_alert("tearing down current container...", is_warn=False)

        try:
            self.container_mgr.teardown()
        except Exception as teardownErr:
            print("teardown hiccup:", teardownErr)  # not fatal, just log it

        cfgs = self.telemetry_panel.get_chosen_configs()
        print("applying config:", cfgs)  # debug, leaving this in

        try:
            self.container_mgr.provision_container(
                mem_limit=cfgs["mem_limit"],
                cpu_pct=cfgs["cpu_limit"],
                storage_size=cfgs["disk_limit"],
                read_only=cfgs["read_only"]
            )
            self.telemetry_panel.set_sus_flag(False)
            self.telemetry_panel.append_alert("ok: sandbox reprovisioned.", is_warn=False)
        except Exception as provErr:
            self.telemetry_panel.append_alert("failed to reprovision: " + str(provErr), is_warn=True)

    def start_container(self):
        connected = self.container_mgr.connect()
        if not connected:
            self.telemetry_panel.append_alert("docker offline - is docker desktop running?", is_warn=True)
            return
        else:
            # connected ok, provision with whatever the sliders are at
            try:
                cfgs = self.telemetry_panel.get_chosen_configs()
                self.container_mgr.provision_container(
                    mem_limit=cfgs["mem_limit"],
                    cpu_pct=cfgs["cpu_limit"],
                    storage_size=cfgs["disk_limit"],
                    read_only=cfgs["read_only"]
                )
                self.telemetry_panel.append_alert("ok: container is up.", is_warn=False)
            except Exception as startErr:
                self.telemetry_panel.append_alert("container failed to start: " + str(startErr), is_warn=True)

    def launch_native_terminal(self):
        # pops open a powershell window connected to the sandbox container
        # user types directly in docker, no python interception
        if not self.container_mgr.container:
            self.telemetry_panel.append_alert("container not running, start it first", is_warn=True)
            return

        cid = self.container_mgr.container.id[:12]
        self.telemetry_panel.append_alert("opening shell for " + cid, is_warn=False)

        def _spawnShell():
            # try bash first - better autocomplete, arrow keys, all that
            # if bash isnt in the image (whyyy) fall back to sh
            # if that also fails, try cmd.exe as last resort
            try:
                dockerCmd = "docker exec -it %s bash" % cid
                subprocess.Popen(
                    ["powershell.exe", "-NoExit", "-Command", dockerCmd],
                    creationflags=subprocess.CREATE_NEW_CONSOLE,
                )
            except Exception as bashErr:
                print("bash spawn failed, trying sh:", bashErr)
                try:
                    dockerCmd = "docker exec -it %s sh" % cid
                    subprocess.Popen(
                        ["powershell.exe", "-NoExit", "-Command", dockerCmd],
                        creationflags=subprocess.CREATE_NEW_CONSOLE,
                    )
                except Exception as shErr:
                    print("sh also failed, trying cmd fallback:", shErr)
                    try:
                        dockerCmd = "docker exec -it %s bash" % cid
                        subprocess.Popen(
                            ["cmd.exe", "/K", dockerCmd],
                            creationflags=subprocess.CREATE_NEW_CONSOLE,
                        )
                    except Exception as cmdErr:
                        print("all shell attempts failed, giving up:", cmdErr)
                        self.root.after(0, lambda: self.telemetry_panel.append_alert(
                            "failed to open shell: " + str(cmdErr), is_warn=True
                        ))

        spawnThread = threading.Thread(target=_spawnShell)
        spawnThread.daemon = True
        spawnThread.start()

    def game_loop(self):
        if not self._first_tick_done:
            print("game loop kicked off")  # i will never remove this print, its load bearing
            self._first_tick_done = True

        self.frameCounter += 1

        # dont hit docker every single frame, that was frying my cpu in early builds
        # polling every N frames keeps things smooth
        shouldPoll = (self.frameCounter % sandbox_config.STATS_POLL_INTERVAL_FRAMES == 0)
        if shouldPoll:
            self._poll_docker_stats()
        else:
            pass  # not polling this frame, thats fine

        self.telemetry_panel.tick()
        self.root.after(sandbox_config.FRAME_MS, self.game_loop)

    def _poll_docker_stats(self):
        if self.container_mgr.container is None:
            return

        # old synchronous approach - DO NOT DO THIS
        # it was freezing the gui for 500ms+ every poll cycle
        # stats = self.container_mgr.get_stats()
        # self.telemetry_panel.update_stats(stats)
        # switched to threaded approach below, way better

        def _bgWorker():
            try:
                statsData = self.container_mgr.get_stats()
                self.telemetry_panel.update_stats(statsData)

                procData = self.container_mgr.list_processes()
                self.telemetry_panel.update_processes(procData)
            except Exception:
                pass  # silent fail is fine here, stats are best-effort

        bgT = threading.Thread(target=_bgWorker)
        bgT.daemon = True
        bgT.start()

    def on_close(self):
        try:
            self.container_mgr.teardown()
        except Exception as e:
            print("teardown error during close:", e)
        self.root.destroy()


def launch_velosandbox_app():
    app_instance = VeloSandboxApp()
    app_instance.build_window()
    app_instance.start_container()
    app_instance.game_loop()
    app_instance.root.mainloop()


if __name__ == "__main__":
    launch_velosandbox_app()
