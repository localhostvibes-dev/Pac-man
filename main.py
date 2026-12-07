import math
import ctypes
import os
import random
import time
import threading
import warnings
from collections import deque
import tkinter as tk

try:
    import winsound
except (ImportError, OSError):
    winsound = None

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CLICK_SOUND_MP3_FILE = os.path.join(APP_DIR, "klik.mp3")
CLICK_SOUND_WAV_FILE = os.path.join(APP_DIR, "klik.wav")
BACKGROUND_MUSIC_FILE = os.path.join(APP_DIR, "backsound.mp3")

PACMAN_SPEED = 2.0
GHOST_RED_SPEED = 2.0
GHOST_PINK_SPEED = 2.0
GHOST_CYAN_SPEED = 1.5
GHOST_ORANGE_SPEED = 2.0
GHOST_FRIGHTENED_FACTOR = 0.55
GHOST_EATEN_SPEED = 4.0

CELL_SIZE = 24
GAME_TICK = 16
HUD_HEIGHT = 48
EXTRA_LIFE_SCORE = 10000

PRESETS = {
    "mudah":  dict(lives=5, speed_start=0.70, chaos=0.40, chase_scale=0.40, fright=9.0),
    "normal": dict(lives=3, speed_start=0.85, chaos=0.20, chase_scale=0.60, fright=7.0),
    "sulit":  dict(lives=3, speed_start=1.00, chaos=0.00, chase_scale=1.00, fright=6.0),
}
DIFFICULTY = "mudah"
P = PRESETS[DIFFICULTY]
START_LIVES = P["lives"]

WALL_FILL = "#05052a"
WALL_EDGE = "#2121ff"

UP, DOWN, LEFT, RIGHT, STOP = (0, -1), (0, 1), (-1, 0), (1, 0), (0, 0)
DIRS = (UP, LEFT, DOWN, RIGHT)

MAZE = [
    "WWWWWWWWWWWWWWWWWWW",
    "W........W........W",
    "WPWW.WWW.W.WWW.WWPW",
    "W.................W",
    "W.WW.W.WWWWW.W.WW.W",
    "W....W...W...W....W",
    "WWWW.WWW.W.WWW.WWWW",
    "WWWW.W.......W.WWWW",
    "WWWW.W.WW-WW.W.WWWW",
    "    ...WHHHW...    ",
    "WWWW.W.WWWWW.W.WWWW",
    "WWWW.W.......W.WWWW",
    "WWWW.W.WWWWW.W.WWWW",
    "W........W........W",
    "W.WW.WWW.W.WWW.WW.W",
    "WP.W...W.S.W...W.PW",
    "W.WW.W.WWWWW.W.WW.W",
    "W....W...W...W....W",
    "WWWW.WWW.W.WWW.WWWW",
    "W.................W",
    "WWWWWWWWWWWWWWWWWWW",
]

GRID_HEIGHT = len(MAZE)
GRID_WIDTH = len(MAZE[0])


def _find(char):
    return [(r, c) for r, row in enumerate(MAZE) for c, ch in enumerate(row) if ch == char]


def _bfs(goal, passable):
    """Peta jarak (jumlah langkah) dari goal ke semua petak yang bisa dilalui."""
    dist = {goal: 0}
    queue = deque([goal])
    while queue:
        r, c = queue.popleft()
        for dx, dy in DIRS:
            n = (r + dy, c + dx)
            if 0 <= n[0] < GRID_HEIGHT and 0 <= n[1] < GRID_WIDTH \
                    and passable(MAZE[n[0]][n[1]]) and n not in dist:
                dist[n] = dist[(r, c)] + 1
                queue.append(n)
    return dist


def _validate_maze():
    """Gagal cepat dengan pesan jelas jika labirin cacat (mis. baris terlalu pendek)."""
    for r, row in enumerate(MAZE):
        if len(row) != GRID_WIDTH:
            raise ValueError(f"Baris labirin {r} panjangnya {len(row)}, seharusnya {GRID_WIDTH}")
    for char, name in (("S", "posisi awal Pac-Man"), ("-", "pintu sarang")):
        if len(_find(char)) != 1:
            raise ValueError(f"Labirin harus punya tepat satu {name} ('{char}')")
    reachable = _bfs(_find("S")[0], lambda ch: ch != "W")
    unreachable = [t for t in _find(".") + _find("P") if t not in reachable]
    if unreachable:
        raise ValueError(f"Pelet tidak terjangkau di petak: {unreachable}")


_validate_maze()

PACMAN_START = _find("S")[0]
DOOR_TILE = _find("-")[0]
EXIT_TILE = (DOOR_TILE[0] - 1, DOOR_TILE[1])
HOME_TILE = (DOOR_TILE[0] + 1, DOOR_TILE[1])
TUNNEL_ROWS = {r for r in range(GRID_HEIGHT) if MAZE[r][0] != "W" and MAZE[r][-1] != "W"}

EXIT_MAP = _bfs(EXIT_TILE, lambda ch: ch != "W")
HOME_MAP = _bfs(HOME_TILE, lambda ch: ch != "W")

MODE_SCHEDULE = [("scatter", 7), ("chase", 20), ("scatter", 7), ("chase", 20),
                 ("scatter", 5), ("chase", 20), ("scatter", 5), ("chase", None)]

GHOST_DEFS = [
    dict(name="Red", color="#ff0000", speed=GHOST_RED_SPEED, corner=(0, GRID_WIDTH - 1),
         start=EXIT_TILE, delay=0.0, dir=LEFT),
    dict(name="Pink", color="#ffb8ff", speed=GHOST_PINK_SPEED, corner=(0, 0),
         start=HOME_TILE, delay=1.0, dir=STOP),
    dict(name="Cyan", color="#00ffff", speed=GHOST_CYAN_SPEED, corner=(GRID_HEIGHT - 1, GRID_WIDTH - 1),
         start=(HOME_TILE[0], HOME_TILE[1] - 1), delay=4.0, dir=STOP),
    dict(name="Orange", color="#ffb852", speed=GHOST_ORANGE_SPEED, corner=(GRID_HEIGHT - 1, 0),
         start=(HOME_TILE[0], HOME_TILE[1] + 1), delay=7.0, dir=STOP),
]

TITLE, MODE_SELECT, READY, PLAYING, FREEZE, DYING, CLEARED, GAME_OVER = (
    "title", "mode_select", "ready", "playing", "freeze", "dying", "cleared", "game_over"
)
HOUSE, LEAVING, ACTIVE, EATEN = "house", "leaving", "active", "eaten"

EPS = 1e-9


def sec(seconds):
    """Detik -> jumlah tick."""
    return int(round(seconds * 1000 / GAME_TICK))


def tile_char(row, col):
    """Karakter petak; di luar grid hanya terbuka pada baris terowongan."""
    if 0 <= row < GRID_HEIGHT:
        if 0 <= col < GRID_WIDTH:
            return MAZE[row][col]
        if row in TUNNEL_ROWS:
            return " "
    return "W"


def is_walkable(row, col):
    """Petak yang boleh dilalui Pac-Man dan hantu yang sedang aktif."""
    return tile_char(row, col) not in "WH-"


def neg(d):
    return (-d[0], -d[1])


class CanvasFacade:
    COLOR_NAMES = {
        "black": "#000000",
        "white": "#ffffff",
        "yellow": "#ffff00",
        "cyan": "#00ffff",
        "red": "#ff0000",
    }

    def __init__(self, widget):
        self.widget = widget
        widget.configure(background="#000000")

    def to_game_coords(self, x, y):
        return float(x), float(y)

    def create_rectangle(self, x1, y1, x2, y2, **options):
        return self.widget.create_rectangle(
            x1, y1, x2, y2,
            fill=options.get("fill"),
            outline=options.get("outline", ""),
            width=options.get("width", 1),
            tags=options.get("tags", ())
        )

    def create_line(self, *coords, **options):
        return self.widget.create_line(
            *coords,
            fill=options.get("fill", "white"),
            width=options.get("width", 1),
            tags=options.get("tags", ())
        )

    def create_oval(self, x1, y1, x2, y2, **options):
        return self.widget.create_oval(
            x1, y1, x2, y2,
            fill=options.get("fill"),
            outline=options.get("outline", ""),
            width=options.get("width", 1),
            tags=options.get("tags", ())
        )

    def create_arc(self, x1, y1, x2, y2, **options):
        return self.widget.create_arc(
            x1, y1, x2, y2,
            start=options.get("start", 0),
            extent=options.get("extent", 360),
            style=tk.PIESLICE,
            fill=options.get("fill"),
            outline=options.get("outline", ""),
            width=options.get("width", 1),
            tags=options.get("tags", ())
        )

    def create_polygon(self, coords, **options):
        if len(coords) == 1:
            coords = coords[0]
        flattened = [coordinate for point in coords for coordinate in point] if (
            len(coords) and isinstance(coords[0], (tuple, list))
        ) else list(coords)
        return self.widget.create_polygon(
            *flattened,
            fill=options.get("fill"),
            outline=options.get("outline", ""),
            width=options.get("width", 1),
            tags=options.get("tags", ())
        )

    def create_text(self, x, y, **options):
        anchor = {"w": "w", "e": "e", "center": "center"}.get(options.get("anchor"), "center")
        return self.widget.create_text(
            x, y,
            text=options.get("text", ""),
            fill=options.get("fill", "white"),
            font=options.get("font", ("Arial", 12)),
            anchor=anchor,
            tags=options.get("tags", ())
        )

    def delete(self, target):
        if target == "all":
            self.widget.delete("all")
        else:
            self.widget.delete(target)

    def itemconfigure(self, target, **options):
        state = options.get("state")
        if state:
            options["state"] = "normal" if state == "normal" else "hidden"
        self.widget.itemconfigure(target, **options)


class GameSurface(tk.Canvas):
    def __init__(self, master):
        width = GRID_WIDTH * CELL_SIZE
        height = GRID_HEIGHT * CELL_SIZE + HUD_HEIGHT
        super().__init__(master, width=width, height=height, background="#000000",
                         highlightthickness=0, takefocus=True)
        self.facade = CanvasFacade(self)
        self.game = None
        self.bind("<Button-1>", self._on_click)

    def _on_click(self, event):
        self.focus_set()
        if self.game is not None:
            self.game.handle_tap(event.x, event.y)
        return "break"


class Entity:
    def __init__(self, tile):
        self.place(tile)

    def place(self, tile):
        row, col = tile
        self.x = float(col * CELL_SIZE)
        self.y = float(row * CELL_SIZE)
        self.dir = STOP

    @property
    def tile(self):
        """Petak (baris, kolom) tempat titik tengah entitas berada."""
        half = CELL_SIZE / 2
        row = int((self.y + half) // CELL_SIZE)
        col = int((self.x + half) // CELL_SIZE)
        if row in TUNNEL_ROWS:
            col %= GRID_WIDTH
        return row, col


class Pacman(Entity):
    def __init__(self):
        super().__init__(PACMAN_START)
        self.facing = LEFT

    def place(self, tile):
        super().place(tile)
        self.facing = LEFT


class Ghost(Entity):
    def __init__(self, spec):
        self.name = spec["name"]
        self.color = spec["color"]
        self.base_speed = spec["speed"]
        self.corner = spec["corner"]
        self.start = spec["start"]
        self.delay = spec["delay"]
        self.start_dir = spec["dir"]
        super().__init__(self.start)
        self.reset(1)

    def reset(self, level):
        self.place(self.start)
        self.dir = self.start_dir
        self.state = ACTIVE if self.delay == 0 else HOUSE
        self.frightened = False
        self.release_at = sec(self.delay * max(0.3, 1 - 0.1 * (level - 1)))


class PacmanGame:
    KEY_DIRS = {
        "Up": UP, "up": UP, "w": UP, "W": UP,
        "Down": DOWN, "down": DOWN, "s": DOWN, "S": DOWN,
        "Left": LEFT, "left": LEFT, "a": LEFT, "A": LEFT,
        "Right": RIGHT, "right": RIGHT, "d": RIGHT, "D": RIGHT,
    }

    def __init__(self, surface, user_data_dir, app):
        self.surface = surface
        self.canvas = surface.facade
        self.app = app
        os.makedirs(user_data_dir, exist_ok=True)
        self.high_score_file = os.path.join(user_data_dir, "pacman_highscore.txt")
        self.high_score = self.load_high_score()
        self.pacman = Pacman()
        self.ghosts = [Ghost(spec) for spec in GHOST_DEFS]
        self.red = self.ghosts[0]
        self.paused = False
        self.frame = 0
        self.edge_color = WALL_EDGE
        self.acc = 0.0
        self.last_time = time.perf_counter()
        self.background_music_alias = None
        self.show_title()
        self.start_background_music()

    def show_title(self):
        """Layar awal sebelum permainan dimulai."""
        self.state = TITLE
        self.paused = False
        self.score = 0
        self.lives = START_LIVES
        self.level = 1
        self.extra_life_given = False
        self.pellets = {}
        self.power_pellets = {}
        self.popup = None
        self.hidden_ghost = None
        self.anim = 0
        self.next_dir = STOP
        self.fruit = None
        self.fruit_timer = 0
        self.canvas.delete("all")

    def show_mode_select(self):
        self.state = MODE_SELECT
        self.canvas.delete("all")

    def handle_tap(self, x, y):
        center_x = GRID_WIDTH * CELL_SIZE / 2
        canvas_height = GRID_HEIGHT * CELL_SIZE + HUD_HEIGHT
        if self.state == TITLE:
            if (center_x - 100 <= x <= center_x + 100
                    and canvas_height - 140 <= y <= canvas_height - 100):
                self.play_click_sound()
                self.show_mode_select()
                return True
        elif self.state == MODE_SELECT:
            if center_x - 120 <= x <= center_x + 120:
                for difficulty, center_y in (
                    ("mudah", 160),
                    ("normal", 240),
                    ("sulit", 320),
                ):
                    if center_y - 25 <= y <= center_y + 25:
                        self.play_click_sound()
                        self.start_with_difficulty(difficulty)
                        return True
                if canvas_height - 140 <= y <= canvas_height - 100:
                    self.play_click_sound()
                    self.show_title()
                    return True
        return False

    def start_with_difficulty(self, difficulty):
        self.stop_background_music()
        self.set_difficulty(difficulty)
        self.new_game()

    def new_game(self):
        self.score = 0
        self.lives = START_LIVES
        self.level = 1
        self.extra_life_given = False
        self.paused = False
        self.start_level()

    def start_level(self):
        self.build_maze_graphics()
        self.reset_positions(first=True)
        self.pellets_eaten = 0
        self.total_pellets = len(self.pellets) + len(self.power_pellets)
        self.fruit = None
        self.fruit_timer = 0
        self.fruit_spawned = False

    def reset_positions(self, first=False):
        self.pacman.place(PACMAN_START)
        self.next_dir = STOP
        for g in self.ghosts:
            g.reset(self.level)
        self.mode_index = 0
        self.set_mode(0)
        self.frightened_timer = 0
        self.ghost_combo = 0
        self.play_ticks = 0
        self.anim = 0
        self.popup = None
        self.hidden_ghost = None
        self.state = READY
        self.timer = sec(3.0 if first else 2.0)

    def set_mode(self, index):
        self.mode_index = index
        self.mode, secs = MODE_SCHEDULE[index]
        if self.mode == "chase" and secs:
            secs *= min(1.0, P["chase_scale"] + 0.10 * (self.level - 1))
        self.mode_timer = sec(secs) if secs else 10 ** 9

    def build_maze_graphics(self):
        c = self.canvas
        c.delete("all")
        self.edge_color = WALL_EDGE
        s = CELL_SIZE
        walls = {(r, col) for r in range(GRID_HEIGHT) for col in range(GRID_WIDTH) if MAZE[r][col] == "W"}

        for r, col in walls:
            x, y = col * s, r * s
            c.create_rectangle(x, y, x + s, y + s, fill=WALL_FILL, outline="")
            if (r - 1, col) not in walls:
                c.create_line(x, y + 1, x + s, y + 1, fill=WALL_EDGE, width=2, tags="wall_edge")
            if (r + 1, col) not in walls:
                c.create_line(x, y + s - 1, x + s, y + s - 1, fill=WALL_EDGE, width=2, tags="wall_edge")
            if (r, col - 1) not in walls:
                c.create_line(x + 1, y, x + 1, y + s, fill=WALL_EDGE, width=2, tags="wall_edge")
            if (r, col + 1) not in walls:
                c.create_line(x + s - 1, y, x + s - 1, y + s, fill=WALL_EDGE, width=2, tags="wall_edge")

        dr, dc = DOOR_TILE
        c.create_line(dc * s + 1, dr * s + s / 2, dc * s + s - 1, dr * s + s / 2, fill="#ffb8ff", width=3)

        self.pellets = {}
        self.power_pellets = {}
        for r, col in _find("."):
            cx, cy = col * s + s / 2, r * s + s / 2
            self.pellets[(r, col)] = c.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill="white", outline="")
        for r, col in _find("P"):
            cx, cy = col * s + s / 2, r * s + s / 2
            self.power_pellets[(r, col)] = c.create_oval(cx - 6, cy - 6, cx + 6, cy + 6,
                                                         fill="#FFB8AE", outline="")

    def on_key(self, key):
        key = {
            "enter": "Return",
            "spacebar": "space",
            "escape": "Escape",
            "esc": "Escape",
            "backspace": "BackSpace",
        }.get(str(key).lower(), key)
        if self.state == TITLE:
            if key in ("Return", "KP_Enter", "space"):
                self.show_mode_select()
            elif key in ("1", "2", "3"):
                self.start_with_difficulty({"1": "mudah", "2": "normal", "3": "sulit"}[key])
            elif key == "Escape":
                self.quit()
            return
        if self.state == MODE_SELECT:
            if key in ("1", "2", "3"):
                self.start_with_difficulty({"1": "mudah", "2": "normal", "3": "sulit"}[key])
            elif key in ("Escape", "BackSpace"):
                self.show_title()
            return
        if key in self.KEY_DIRS:
            self.set_direction(self.KEY_DIRS[key])
        elif key in ("space", "p", "P"):
            self.toggle_pause()
        elif key in ("r", "R"):
            self.new_game()
        elif key == "Escape":
            self.quit()

    def set_difficulty(self, difficulty):
        global DIFFICULTY, P, START_LIVES
        DIFFICULTY = difficulty
        P = PRESETS[difficulty]
        START_LIVES = P["lives"]
        self.lives = START_LIVES

    def play_sound(self, frequency, duration=80):
        if winsound is None:
            return

        def beep():
            try:
                winsound.Beep(max(37, min(32767, int(frequency))), max(1, int(duration)))
            except (RuntimeError, OSError):
                pass

        threading.Thread(target=beep, daemon=True).start()

    def play_click_sound(self):
        if os.path.isfile(CLICK_SOUND_MP3_FILE):
            threading.Thread(
                target=self._play_mp3_click,
                daemon=True,
            ).start()
        elif os.path.isfile(CLICK_SOUND_WAV_FILE) and winsound is not None:
            winsound.PlaySound(
                CLICK_SOUND_WAV_FILE,
                winsound.SND_FILENAME | winsound.SND_ASYNC,
            )
        else:
            raise FileNotFoundError(
                f"Place {os.path.basename(CLICK_SOUND_MP3_FILE)} or "
                f"{os.path.basename(CLICK_SOUND_WAV_FILE)} beside main.py"
            )

    def start_background_music(self):
        if self.background_music_alias is not None:
            return
        if not os.path.isfile(BACKGROUND_MUSIC_FILE):
            warnings.warn(
                f"Backsound tidak ditemukan: {BACKGROUND_MUSIC_FILE}",
                RuntimeWarning,
                stacklevel=2,
            )
            return

        alias = f"pacman_music_{id(self)}"
        path = os.path.abspath(BACKGROUND_MUSIC_FILE)
        self._send_mci(f'open "{path}" type mpegvideo alias {alias}')
        try:
            self._send_mci(f"play {alias} repeat")
        except OSError:
            self._send_mci(f"close {alias}")
            raise
        self.background_music_alias = alias

    def stop_background_music(self):
        alias = self.background_music_alias
        if alias is None:
            return
        try:
            self._send_mci(f"stop {alias}")
        finally:
            try:
                self._send_mci(f"close {alias}")
            finally:
                self.background_music_alias = None

    @staticmethod
    def _play_mp3_click():
        alias = f"pacman_click_{threading.get_ident()}"
        path = os.path.abspath(CLICK_SOUND_MP3_FILE)
        PacmanGame._send_mci(f'open "{path}" type mpegvideo alias {alias}')
        try:
            PacmanGame._send_mci(f"play {alias} wait")
        finally:
            PacmanGame._send_mci(f"close {alias}")

    @staticmethod
    def _send_mci(command):
        winmm = ctypes.WinDLL("winmm")
        send_string = winmm.mciSendStringW
        send_string.argtypes = (
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_uint,
            ctypes.c_void_p,
        )
        send_string.restype = ctypes.c_uint
        get_error = winmm.mciGetErrorStringW
        get_error.argtypes = (
            ctypes.c_uint,
            ctypes.c_wchar_p,
            ctypes.c_uint,
        )
        get_error.restype = ctypes.c_int

        result = send_string(command, None, 0, None)
        if result:
            message = ctypes.create_unicode_buffer(256)
            if get_error(result, message, len(message)):
                raise OSError(message.value)
            raise OSError(f"MCI audio error {result}")

    def set_direction(self, d):
        self.next_dir = d
        p = self.pacman
        if self.state == PLAYING and not self.paused and p.dir != STOP and d == neg(p.dir):
            p.dir = d

    def toggle_pause(self):
        if self.state not in (TITLE, MODE_SELECT, GAME_OVER):
            self.paused = not self.paused

    def quit(self):
        self.stop_background_music()
        self.save_high_score()
        self.app.stop()

    def load_high_score(self):
        try:
            with open(self.high_score_file, "r", encoding="utf-8") as f:
                return int(f.read().strip())
        except (OSError, UnicodeDecodeError, ValueError):
            return 0

    def save_high_score(self):
        try:
            with open(self.high_score_file, "w", encoding="utf-8") as f:
                f.write(str(self.high_score))
        except OSError:
            pass

    def add_score(self, points):
        self.score += points
        if self.score > self.high_score:
            self.high_score = self.score
        if not self.extra_life_given and self.score >= EXTRA_LIFE_SCORE:
            self.extra_life_given = True
            self.lives += 1

    @staticmethod
    def at_center(e):
        fx, fy = e.x / CELL_SIZE, e.y / CELL_SIZE
        return abs(fx - round(fx)) < 1e-6 and abs(fy - round(fy)) < 1e-6

    def advance(self, e, speed, on_center):
        remaining = speed
        for _ in range(4):
            if remaining <= EPS:
                break
            if self.at_center(e):
                e.x = round(e.x / CELL_SIZE) * CELL_SIZE
                e.y = round(e.y / CELL_SIZE) * CELL_SIZE
                row, col = round(e.y / CELL_SIZE), round(e.x / CELL_SIZE)
                if col < 0:
                    e.x, col = (GRID_WIDTH - 1) * CELL_SIZE, GRID_WIDTH - 1
                elif col >= GRID_WIDTH:
                    e.x, col = 0.0, 0
                on_center(e, row, col)
            if e.dir == STOP:
                break
            horizontal = e.dir[0] != 0
            pos = e.x if horizontal else e.y
            step_dir = e.dir[0] if horizontal else e.dir[1]
            t = pos / CELL_SIZE
            target = (math.floor(t + EPS) + 1) if step_dir > 0 else (math.ceil(t - EPS) - 1)
            dist = abs(target * CELL_SIZE - pos)
            step = min(remaining, dist)
            pos += step_dir * step
            if step >= dist - EPS:
                pos = float(target * CELL_SIZE)
            if horizontal:
                e.x = pos
            else:
                e.y = pos
            remaining -= step

    def pacman_decide(self, p, row, col):
        nd = self.next_dir
        if nd != STOP and is_walkable(row + nd[1], col + nd[0]):
            p.dir = nd
        if not is_walkable(row + p.dir[1], col + p.dir[0]):
            p.dir = STOP

    def move_pacman(self):
        p = self.pacman
        self.advance(p, PACMAN_SPEED, self.pacman_decide)
        if p.dir != STOP:
            p.facing = p.dir
            self.anim += 1

        tile = p.tile
        if tile in self.pellets:
            self.canvas.delete(self.pellets.pop(tile))
            self.add_score(10)
            self.pellets_eaten += 1
            self.play_sound(650, 25)
            if not self.fruit_spawned and self.pellets_eaten >= max(1, self.total_pellets // 2):
                self.spawn_fruit()
        elif tile in self.power_pellets:
            self.canvas.delete(self.power_pellets.pop(tile))
            self.add_score(50)
            self.activate_power()
            self.pellets_eaten += 1
            self.play_sound(880, 120)

        if self.fruit and tile == self.fruit:
            self.add_score(100 * self.level)
            self.play_sound(1200, 180)
            self.fruit = None
            self.canvas.delete("fruit")

    def activate_power(self):
        self.frightened_timer = sec(max(2.0, P["fright"] - 0.5 * (self.level - 1)))
        self.ghost_combo = 0
        for g in self.ghosts:
            if g.state == ACTIVE:
                g.frightened = True
                g.dir = neg(g.dir)

    def spawn_fruit(self):
        self.fruit_spawned = True
        self.fruit = (13, 10)
        self.fruit_timer = sec(10.0)

    def ghost_speed(self, g):
        if g.state == EATEN:
            return GHOST_EATEN_SPEED
        factor = min(P["speed_start"] + 0.06 * (self.level - 1), 1.4)
        speed = min(g.base_speed * factor, PACMAN_SPEED * 0.95)
        if g.state == ACTIVE and g.frightened:
            speed *= GHOST_FRIGHTENED_FACTOR
        return speed

    @staticmethod
    def step_along(dist_map, row, col):
        best, best_d = STOP, dist_map.get((row, col), 10 ** 9)
        for d in DIRS:
            n = (row + d[1], col + d[0])
            if n in dist_map and dist_map[n] < best_d:
                best, best_d = d, dist_map[n]
        return best

    def ghost_target(self, g):
        if self.mode == "scatter":
            return g.corner
        pr, pc = self.pacman.tile
        fx, fy = self.pacman.facing
        if g.name == "Red":
            return pr, pc
        if g.name == "Pink":
            return pr + 4 * fy, pc + 4 * fx
        if g.name == "Cyan":
            rr, rc = self.red.tile
            return 2 * (pr + 2 * fy) - rr, 2 * (pc + 2 * fx) - rc
        r, c = g.tile
        return (pr, pc) if (r - pr) ** 2 + (c - pc) ** 2 > 64 else g.corner

    def ghost_decide(self, g, row, col):
        if g.state == LEAVING:
            if (row, col) != EXIT_TILE:
                g.dir = self.step_along(EXIT_MAP, row, col)
                return
            g.state = ACTIVE
        elif g.state == EATEN:
            if (row, col) == HOME_TILE:
                g.state = LEAVING
                g.dir = self.step_along(EXIT_MAP, row, col)
            else:
                g.dir = self.step_along(HOME_MAP, row, col)
            return

        back = neg(g.dir)
        options = [d for d in DIRS if d != back and is_walkable(row + d[1], col + d[0])]
        if not options:
            options = [back] if is_walkable(row + back[1], col + back[0]) else [STOP]
        chaos = max(0.0, P["chaos"] - 0.03 * (self.level - 1)) if P["chaos"] > 0 else 0.0
        if g.frightened or (self.mode == "chase" and random.random() < chaos):
            g.dir = random.choice(options)
        else:
            tr, tc = self.ghost_target(g)
            g.dir = min(options, key=lambda d: (row + d[1] - tr) ** 2 + (col + d[0] - tc) ** 2)

    def move_ghost(self, g):
        if g.state == HOUSE:
            return
        self.advance(g, self.ghost_speed(g), self.ghost_decide)

    def tick_modes(self):
        self.play_ticks += 1
        if self.fruit is not None:
            self.fruit_timer -= 1
            if self.fruit_timer <= 0:
                self.fruit = None
                self.canvas.delete("fruit")
        if self.frightened_timer > 0:
            self.frightened_timer -= 1
            if self.frightened_timer == 0:
                for g in self.ghosts:
                    g.frightened = False
                self.ghost_combo = 0
        else:
            self.mode_timer -= 1
            if self.mode_timer <= 0:
                self.set_mode(min(self.mode_index + 1, len(MODE_SCHEDULE) - 1))
                for g in self.ghosts:
                    if g.state == ACTIVE:
                        g.dir = neg(g.dir)
        for g in self.ghosts:
            if g.state == HOUSE and self.play_ticks >= g.release_at:
                g.state = LEAVING

    def check_collisions(self):
        p = self.pacman
        for g in self.ghosts:
            if g.state in (HOUSE, EATEN):
                continue
            if math.hypot(g.x - p.x, g.y - p.y) < CELL_SIZE * 0.6:
                if g.frightened:
                    self.eat_ghost(g)
                    return
                self.kill_pacman()
                return

    def eat_ghost(self, g):
        points = 200 * (2 ** min(self.ghost_combo, 3))
        self.ghost_combo += 1
        self.add_score(points)
        self.play_sound(1100, 150)
        g.state, g.frightened = EATEN, False
        self.popup = (g.x, g.y, str(points))
        self.hidden_ghost = g
        self.state, self.timer = FREEZE, sec(0.6)

    def kill_pacman(self):
        self.lives -= 1
        self.play_sound(180, 300)
        self.state, self.timer = DYING, sec(1.6)

    def update(self):
        if self.state in (TITLE, MODE_SELECT):
            self.frame += 1
            self.anim += 1
            return
        if self.paused:
            return
        self.frame += 1
        if self.state == READY:
            self.timer -= 1
            if self.timer <= 0:
                self.state = PLAYING
        elif self.state == PLAYING:
            self.tick_modes()
            self.move_pacman()
            if not self.pellets and not self.power_pellets:
                self.state, self.timer = CLEARED, sec(2.0)
                return
            self.check_collisions()
            if self.state != PLAYING:
                return
            for g in self.ghosts:
                self.move_ghost(g)
            self.check_collisions()
        elif self.state == FREEZE:
            self.timer -= 1
            if self.timer <= 0:
                self.popup = self.hidden_ghost = None
                self.state = PLAYING
        elif self.state == DYING:
            self.timer -= 1
            if self.timer <= 0:
                if self.lives <= 0:
                    self.state = GAME_OVER
                    self.save_high_score()
                else:
                    self.reset_positions()
        elif self.state == CLEARED:
            self.timer -= 1
            if self.timer <= 0:
                self.level += 1
                self.start_level()

    def loop(self, _dt=0):
        now = time.perf_counter()
        self.acc = min(self.acc + (now - self.last_time) * 1000, GAME_TICK * 5)
        self.last_time = now
        while self.acc >= GAME_TICK:
            self.update()
            self.acc -= GAME_TICK
        self.draw()

    def draw(self):
        if self.state == TITLE:
            self.draw_title()
            return
        if self.state == MODE_SELECT:
            self.draw_mode_select()
            return
        c = self.canvas
        c.delete("dyn")

        blink = self.paused or (self.frame // 20) % 2 == 0
        for item in self.power_pellets.values():
            c.itemconfigure(item, state="normal" if blink else "hidden")

        edge = "white" if self.state == CLEARED and (self.frame // 10) % 2 else WALL_EDGE
        if edge != self.edge_color:
            self.edge_color = edge
            c.itemconfigure("wall_edge", fill=edge)

        if self.state not in (DYING, CLEARED):
            for g in self.ghosts:
                if g is not self.hidden_ghost:
                    self.draw_ghost(g)
        self.draw_pacman()
        if self.popup:
            x, y, text = self.popup
            c.create_text(x + CELL_SIZE / 2, y + CELL_SIZE / 2, text=text, fill="cyan",
                          font=("Arial", 10, "bold"), tags="dyn")
        self.draw_fruit()
        self.draw_hud()
        self.draw_overlay()

    def draw_fruit(self):
        if self.fruit is None:
            return
        r, col = self.fruit
        cx = col * CELL_SIZE + CELL_SIZE / 2
        cy = r * CELL_SIZE + CELL_SIZE / 2
        c = self.canvas
        c.create_oval(cx - 7, cy - 6, cx + 7, cy + 8, fill="#ff4da6", outline="#ffffff", tags=("dyn", "fruit"))
        c.create_line(cx - 1, cy - 7, cx + 4, cy - 11, fill="#55cc55", width=2, tags=("dyn", "fruit"))

    def draw_pacman(self):
        c, p, s = self.canvas, self.pacman, CELL_SIZE
        box = (p.x + 2, p.y + 2, p.x + s - 2, p.y + s - 2)
        if self.state == DYING:
            progress = 1 - self.timer / sec(1.6)
            extent = 360 * (1 - progress)
            if extent > 2:
                c.create_arc(*box, start=270 - extent / 2, extent=extent,
                             fill="yellow", outline="", tags="dyn")
            return
        half = 4 + 36 * abs(math.sin(self.anim * 0.3))
        angle = {RIGHT: 0, UP: 90, LEFT: 180, DOWN: 270}[p.facing]
        c.create_arc(*box, start=angle + half, extent=360 - 2 * half,
                     fill="yellow", outline="", tags="dyn")

    def draw_ghost(self, g):
        c, s, pad = self.canvas, CELL_SIZE, 2
        x, y = g.x, g.y
        left, right, top, bottom = x + pad, x + s - pad, y + pad, y + s - pad
        mid = y + s / 2

        if g.state != EATEN:
            if g.frightened:
                flashing = self.frightened_timer < sec(2) and (self.frame // 10) % 2 == 0
                body = "white" if flashing else "#2121de"
            else:
                body = g.color
            c.create_arc(left, top, right, top + (right - left), start=0, extent=180,
                         fill=body, outline="", tags="dyn")
            teeth, tw = 3, (right - left) / 3
            depth = 4 if (self.frame // 8) % 2 == 0 else 2
            pts = [left, mid, right, mid, right, bottom]
            x0 = right
            for _ in range(teeth):
                pts += [x0 - tw / 2, bottom - depth, x0 - tw, bottom]
                x0 -= tw
            c.create_polygon(pts, fill=body, outline="", tags="dyn")

        if g.frightened and g.state != EATEN:
            face = "#ffb8ae"
            for ex in (x + 8, x + 16):
                c.create_oval(ex - 1.5, y + 9, ex + 1.5, y + 12, fill=face, outline="", tags="dyn")
            c.create_line(x + 5, y + 17, x + 8, y + 15, x + 11, y + 17, x + 14, y + 15,
                          x + 17, y + 17, x + 19, y + 15, fill=face, width=1, tags="dyn")
        else:
            ox, oy = g.dir[0] * 1.5, g.dir[1] * 1.5
            for ex in (x + 8, x + 16):
                c.create_oval(ex - 3.2, y + 6, ex + 3.2, y + 14, fill="white", outline="", tags="dyn")
                c.create_oval(ex - 1.5 + ox, y + 8.5 + oy, ex + 1.5 + ox, y + 11.5 + oy,
                              fill="#1a1aff", outline="", tags="dyn")

    def draw_hud(self):
        c = self.canvas
        w = GRID_WIDTH * CELL_SIZE
        y1 = GRID_HEIGHT * CELL_SIZE + 14
        y2 = GRID_HEIGHT * CELL_SIZE + 35
        bold = ("Arial", 12, "bold")
        c.create_text(10, y1, text=f"SKOR: {self.score}", fill="white", font=bold, anchor="w", tags="dyn")
        c.create_text(w / 2, y1, text=f"REKOR: {self.high_score}", fill="#ffd700", font=bold, tags="dyn")
        c.create_text(w - 10, y1, text=f"LEVEL {self.level}", fill="cyan", font=bold, anchor="e", tags="dyn")
        for i in range(max(self.lives, 0)):
            x = 10 + i * 22
            c.create_arc(x, y2 - 8, x + 16, y2 + 8, start=30, extent=300,
                         fill="yellow", outline="", tags="dyn")
        c.create_text(w - 10, y2, text="Spasi: jeda   R: ulang", fill="#888888",
                      font=("Arial", 8), anchor="e", tags="dyn")

    def banner(self, text, color, sub=None, size=26):
        c = self.canvas
        cx = GRID_WIDTH * CELL_SIZE / 2
        cy = GRID_HEIGHT * CELL_SIZE / 2
        h = 70 if sub else 50
        c.create_rectangle(cx - 150, cy - h / 2, cx + 150, cy + h / 2, fill="black",
                           outline=color, width=2, tags="dyn")
        c.create_text(cx, cy - (10 if sub else 0), text=text, fill=color,
                      font=("Arial", size, "bold"), tags="dyn")
        if sub:
            c.create_text(cx, cy + 20, text=sub, fill="white", font=("Arial", 11), tags="dyn")

    def draw_title(self):
        c = self.canvas
        c.delete("dyn")
        w = GRID_WIDTH * CELL_SIZE
        h = GRID_HEIGHT * CELL_SIZE + HUD_HEIGHT
        cx = w / 2

        c.create_rectangle(12, 12, w - 12, h - 12, outline=WALL_EDGE, width=3, tags="dyn")
        c.create_rectangle(20, 20, w - 20, h - 20, outline="#3a3aff", width=1, tags="dyn")

        c.create_text(cx, 78, text="PAC-MAN", fill="yellow",
                      font=("Arial", 40, "bold"), tags="dyn")
        c.create_text(cx, 132, text=f"REKOR  {self.high_score}", fill="#ffd700",
                      font=("Arial", 12, "bold"), tags="dyn")

        parade_y = 178
        batas_min_x = 24
        batas_maks_x = w - 24 - CELL_SIZE
        jarak = batas_maks_x - batas_min_x
        base_pos = self.frame * 1.8

        px = batas_min_x + base_pos % jarak
        self._draw_title_pacman(px, parade_y, RIGHT)

        for i in range(4):
            dx = batas_min_x + (base_pos + 36 + i * 16) % jarak
            c.create_oval(dx, parade_y + 10, dx + 6, parade_y + 16,
                          fill="white", outline="", tags="dyn")

        for i, spec in enumerate(GHOST_DEFS):
            gx = batas_min_x + (base_pos + 110 + i * 36) % jarak
            self._draw_title_ghost(gx, parade_y, spec["color"], RIGHT)

        legend_y = 230
        c.create_text(cx, legend_y, text="KARAKTER", fill="#888888",
                      font=("Arial", 9, "bold"), tags="dyn")
        names = [("Blinky", "#ff0000"), ("Pinky", "#ffb8ff"),
                 ("Inky", "#00ffff"), ("Clyde", "#ffb852")]
        start_x = cx - 150
        for i, (name, color) in enumerate(names):
            x = start_x + i * 100
            self._draw_title_ghost(x, legend_y + 18, color, DOWN)
            c.create_text(x + 12, legend_y + 52, text=name, fill=color,
                          font=("Arial", 9, "bold"), tags="dyn")

        c.create_text(cx, 325, text="KONTROL", fill="#888888",
                      font=("Arial", 9, "bold"), tags="dyn")
        c.create_text(cx, 355, text="Gunakan tombol arah di bawah layar untuk bergerak",
                      fill="white",
                      font=("Arial", 11), tags="dyn")
        c.create_text(cx, 375, text="Spasi / P : jeda   •   R : ulang",
                      fill="white", font=("Arial", 11), tags="dyn")
        c.create_rectangle(cx - 100, h - 140, cx + 100, h - 100,
                           fill="#ffd700", outline="#fff0a0", width=2, tags="dyn")
        c.create_text(cx, h - 120, text="MULAI", fill="#05052a",
                      font=("Arial", 12, "bold"), tags="dyn")

    def draw_mode_select(self):
        c = self.canvas
        c.delete("dyn")
        w = GRID_WIDTH * CELL_SIZE
        h = GRID_HEIGHT * CELL_SIZE + HUD_HEIGHT
        cx = w / 2

        c.create_rectangle(12, 12, w - 12, h - 12, outline=WALL_EDGE, width=3, tags="dyn")
        c.create_rectangle(20, 20, w - 20, h - 20, outline="#3a3aff", width=1, tags="dyn")
        c.create_text(cx, 65, text="PILIH MODE PERMAINAN", fill="yellow",
                      font=("Arial", 22, "bold"), tags="dyn")
        c.create_text(cx, 100, text="Tentukan tingkat tantanganmu",
                      fill="#ffb8ff", font=("Arial", 11), tags="dyn")

        buttons = (
            (160, "EASY", "#48d17a", "#05200c"),
            (240, "MEDIUM", "#ffd700", "#05052a"),
            (320, "HARD", "#e74747", "white"),
        )
        for y, label, fill, text_color in buttons:
            c.create_rectangle(cx - 120, y - 25, cx + 120, y + 25,
                               fill=fill, outline="white", width=1, tags="dyn")
            c.create_text(cx, y, text=label, fill=text_color,
                          font=("Arial", 12, "bold"), tags="dyn")

        descriptions = (
            (200, "5 nyawa  •  Hantu lebih lambat  •  Power lebih lama", "#48d17a"),
            (280, "3 nyawa  •  Kecepatan dan tantangan seimbang", "#ffd700"),
            (360, "3 nyawa  •  Hantu lebih cepat  •  Power lebih singkat", "#ff6969"),
        )
        for y, description, color in descriptions:
            c.create_text(cx, y, text=description, fill=color,
                          font=("Arial", 9, "bold"), tags="dyn")
        c.create_rectangle(cx - 100, h - 140, cx + 100, h - 100,
                           fill="#33334d", outline="#9999bb", width=1, tags="dyn")
        c.create_text(cx, h - 120, text="KEMBALI", fill="white",
                      font=("Arial", 10, "bold"), tags="dyn")

    def _draw_title_pacman(self, x, y, facing):
        s = CELL_SIZE
        box = (x + 2, y + 2, x + s - 2, y + s - 2)
        half = 4 + 36 * abs(math.sin(self.anim * 0.3))
        angle = {RIGHT: 0, UP: 90, LEFT: 180, DOWN: 270}[facing]
        self.canvas.create_arc(*box, start=angle + half, extent=360 - 2 * half,
                               fill="yellow", outline="", tags="dyn")

    def _draw_title_ghost(self, x, y, color, facing):
        c, s, pad = self.canvas, CELL_SIZE, 2
        left, right, top, bottom = x + pad, x + s - pad, y + pad, y + s - pad
        mid = y + s / 2
        c.create_arc(left, top, right, top + (right - left), start=0, extent=180,
                     fill=color, outline="", tags="dyn")
        teeth, tw = 3, (right - left) / 3
        depth = 4 if (self.frame // 8) % 2 == 0 else 2
        pts = [left, mid, right, mid, right, bottom]
        x0 = right
        for _ in range(teeth):
            pts += [x0 - tw / 2, bottom - depth, x0 - tw, bottom]
            x0 -= tw
        c.create_polygon(pts, fill=color, outline="", tags="dyn")
        ox, oy = facing[0] * 1.5, facing[1] * 1.5
        for ex in (x + 8, x + 16):
            c.create_oval(ex - 3.2, y + 6, ex + 3.2, y + 14, fill="white", outline="", tags="dyn")
            c.create_oval(ex - 1.5 + ox, y + 8.5 + oy, ex + 1.5 + ox, y + 11.5 + oy,
                          fill="#1a1aff", outline="", tags="dyn")

    def draw_overlay(self):
        if self.state == GAME_OVER:
            self.banner("GAME OVER", "red", "Tekan 'R' untuk Main Lagi")
        elif self.paused:
            self.banner("PAUSED", "cyan", "Tekan Spasi untuk lanjut", size=24)
        elif self.state == READY:
            r, c = HOME_TILE[0] + 2, HOME_TILE[1]
            self.canvas.create_text(c * CELL_SIZE + CELL_SIZE / 2, r * CELL_SIZE + CELL_SIZE / 2,
                                    text="READY!", fill="yellow", font=("Arial", 14, "bold"), tags="dyn")


class PacmanApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Pac-Man - Enhanced Edition")
        self.root.configure(background="#111122")
        self.root.resizable(False, False)

        container = tk.Frame(self.root, background="#111122", padx=8, pady=6)
        container.pack()
        self.surface = GameSurface(container)
        self.surface.pack()

        user_data_dir = os.path.join(
            os.environ.get("APPDATA") or os.path.expanduser("~"),
            "Pac-Man-Enhanced",
        )
        self.game = PacmanGame(self.surface, user_data_dir, self)
        self.surface.game = self.game

        self.control_panel = tk.Frame(
            container,
            background="#111122",
            width=GRID_WIDTH * CELL_SIZE,
            height=176,
        )
        self.control_panel.pack_propagate(False)
        dpad = tk.Frame(self.control_panel, background="#111122")
        dpad.pack(side="left", padx=(50, 0))
        buttons = {
            "up": (UP, "▲"),
            "down": (DOWN, "▼"),
            "left": (LEFT, "◀"),
            "right": (RIGHT, "▶"),
        }
        for row in range(3):
            dpad.grid_rowconfigure(row, weight=1)
            dpad.grid_columnconfigure(row, weight=1)

        def direction_button(name):
            direction, label = buttons[name]
            button = tk.Button(
                dpad,
                text=label,
                font=("Arial", 18),
                width=3,
                height=1,
                bg="#1f1f4c",
                fg="white",
                activebackground="#303068",
                command=lambda: self.game.set_direction(direction),
            )
            return button

        direction_button("up").grid(row=0, column=1, padx=2, pady=2)
        direction_button("left").grid(row=1, column=0, padx=2, pady=2)
        tk.Label(dpad, width=3, height=1, background="#111122").grid(row=1, column=1)
        direction_button("right").grid(row=1, column=2, padx=2, pady=2)
        direction_button("down").grid(row=2, column=1, padx=2, pady=2)

        action_panel = tk.Frame(self.control_panel, background="#111122")
        action_panel.pack(side="right", padx=(0, 70))

        def action_button(label, command):
            return tk.Button(
                action_panel,
                text=label,
                font=("Arial", 10, "bold"),
                width=10,
                bg="#1f1f4c",
                fg="white",
                activebackground="#303068",
                command=command,
            )

        self.pause_button = action_button("PAUSE", self.game.toggle_pause)
        self.pause_button.pack(pady=3)
        action_button("KEMBALI", self.game.show_mode_select).pack(pady=3)
        action_button("ULANG", self.game.new_game).pack(pady=3)

        self.root.bind_all("<KeyPress>", self._on_key_down)
        self.root.protocol("WM_DELETE_WINDOW", self.stop)
        self.surface.focus_set()
        self._frame()

    def _frame(self):
        self.game.loop(GAME_TICK / 1000)
        pause_label = "LANJUT" if self.game.paused else "PAUSE"
        if self.pause_button.cget("text") != pause_label:
            self.pause_button.configure(text=pause_label)
        if self.game.state in (TITLE, MODE_SELECT):
            if self.control_panel.winfo_manager():
                self.control_panel.pack_forget()
        elif not self.control_panel.winfo_ismapped():
            self.control_panel.pack(pady=(6, 0), anchor="w")
        self.root.after(GAME_TICK, self._frame)

    def _on_key_down(self, event):
        key = event.keysym
        if key == "Return":
            key = "enter"
        elif key == "space":
            key = "space"
        self.game.on_key(key)
        return "break"

    def stop(self):
        if hasattr(self, "game"):
            self.game.stop_background_music()
            self.game.save_high_score()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    PacmanApp().run()
