# sandbox_config.py
# just a dumping ground for constants so i stop hardcoding hex codes everywhere
# started this file like week 1 and never really cleaned it up lol

# docker / container stuff 
CONTAINER_IMAGE = "ubuntu:latest"
EXEC_TIMEOUT_SEC = 15  # commands get killed (well, "killed") after this long

# default resource settings, no longer hardcoded everywhere lol
# user adjusts these on the right config panel now, pretty sick
DEFAULT_CPU_LIMIT = 0.5  # 50% of core
DEFAULT_MEM_LIMIT = "2048m"
DEFAULT_STORAGE_LIMIT = "120g"
DEFAULT_READONLY_FS = False

# option arrays for limits
CPU_LIMITS = [0.1, 0.25, 0.5, 0.75, 1.0] # proportion of one core
MEM_LIMITS = ["64m", "128m", "256m", "512m"]
DISK_LIMITS = ["100m", "250m", "500m", "1g"]

MEM_LIMIT = "128m"
MEMSWAP_LIMIT = "128m"  # same as mem_limit on purpose -> disables swap, no cheesing the mem cap
CPU_PERIOD = 100000
CPU_QUOTA = 10000  # 10% of one core, plenty for ls/cat/echo type stuff

# render loop stuff 
TARGET_FPS = 60
FRAME_MS = int(1000 / TARGET_FPS)  # ~16ms per tick

# history# max scrollback
MAX_HISTORY = 200

# window geometry 
WINDOW_W = 600
WINDOW_H = 800

# padding / layout 
PADDING = 24  # keep this consistent everywhere or the layout looks like trash
LINE_HEIGHT = 16

# fonts 
FONT_FAMILY = "Consolas"
FONT_SIZE = 12

# color palette 
# dark glassmorphic deep space vibe based on image ref
COLORS = {
    "bg": "#1c1b29",          # super dark purple
    "panel": "#2a2938",       # raised card purple
    "border": "#3a394a",      # slightly lighter card borders
    "accent": "#a855f7",      # bright neon purple for icons/buttons
    "warn": "#f59e0b",        # waitlist orange for warnings
    "text": "#ffffff",        # crisp white
    "dim": "#9ca3af",         # light gray/dim 
    "slate": "#60a5fa"        # gradient secondary (blueish)
}

# ugh ok so i started refactoring everything to pull from COLORS dict
# but half my old code still references these flat vars, never went back
# and fixed it. todo: fix later (yeah right)
BG_COLOR = COLORS["bg"]
PANEL_COLOR = COLORS["panel"]
BORDER_COLOR = COLORS["border"]
ACCENT = COLORS["accent"]
WARN_COLOR = COLORS["warn"]
TEXT_COLOR = COLORS["text"]
DIM_COLOR = COLORS["dim"]

# average pixel width estimate for a single monospace char at FONT_SIZE 12
# this is NOT accurate, it's just a rough first pass number, used in the
# console's wrap function before it does the real per-char measuring
AVG_CHAR_PX = 7

# how many frames between each docker stats poll (throttled so we're not
# hammering the docker api 60 times a second, that was lagging my laptop bad)
STATS_POLL_INTERVAL_FRAMES = 30
