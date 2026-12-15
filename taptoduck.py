#!/usr/bin/env python3

import argparse
import ctypes
import glob
import importlib.util
import os
import re
import select
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

SPECIAL_KEYS = {
    "enter": "ENTER",
    "tab": "TAB",
    "backspace": "BACKSPACE",
    "delete": "DELETE",
    "insert": "INSERT",
    "esc": "ESCAPE",
    "up": "UPARROW",
    "down": "DOWNARROW",
    "left": "LEFTARROW",
    "right": "RIGHTARROW",
    "home": "HOME",
    "end": "END",
    "page_up": "PAGEUP",
    "page_down": "PAGEDOWN",
    "caps_lock": "CAPSLOCK",
    "num_lock": "NUMLOCK",
    "print_screen": "PRINTSCREEN",
    "scroll_lock": "SCROLLLOCK",
    "pause": "PAUSE",
    "menu": "MENU",
    "f1": "F1",
    "f2": "F2",
    "f3": "F3",
    "f4": "F4",
    "f5": "F5",
    "f6": "F6",
    "f7": "F7",
    "f8": "F8",
    "f10": "F10",
    "f11": "F11",
    "f12": "F12",
}

MODIFIER_NAMES = {
    "ctrl": "ctrl",
    "ctrl_l": "ctrl",
    "ctrl_r": "ctrl",
    "shift": "shift",
    "shift_l": "shift",
    "shift_r": "shift",
    "alt": "alt",
    "alt_l": "alt",
    "alt_r": "alt",
    "alt_gr": "altgr",
    "cmd": "gui",
    "cmd_l": "gui",
    "cmd_r": "gui",
}

MOD_KEYS = ("ctrl", "shift", "alt", "gui", "altgr")

COMBO_ORDER = (
    ("ctrl", "CTRL"),
    ("alt", "ALT"),
    ("shift", "SHIFT"),
    ("gui", "GUI"),
)

US_SHIFT_TO_BASE = {
    "!": "1",
    "@": "2",
    "#": "3",
    "$": "4",
    "%": "5",
    "^": "6",
    "&": "7",
    "*": "8",
    "(": "9",
    ")": "0",
    "~": "`",
    "_": "-",
    "+": "=",
    "{": "[",
    "}": "]",
    "|": "\\",
    ":": ";",
    '"': "'",
    "<": ",",
    ">": ".",
    "?": "/",
}

DEFAULT_START_DELAY_MS = 1000
DEFAULT_COMMAND_DELAY_MS = 150
MAX_STRING_LEN = 128
PYNPUT_REPEAT_RELEASE_GAP = 0.015

BANNER = r"""
████████╗ █████╗ ██████╗ ████████╗ ██████╗ ██████╗ ██╗   ██╗ ██████╗██╗  ██╗
╚══██╔══╝██╔══██╗██╔══██╗╚══██╔══╝██╔═══██╗██╔══██╗██║   ██║██╔════╝██║ ██╔╝
   ██║   ███████║██████╔╝   ██║   ██║   ██║██║  ██║██║   ██║██║     █████╔╝
   ██║   ██╔══██║██╔═══╝    ██║   ██║   ██║██║  ██║██║   ██║██║     ██╔═██╗
   ██║   ██║  ██║██║        ██║   ╚██████╔╝██████╔╝╚██████╔╝╚██████╗██║  ██╗
   ╚═╝   ╚═╝  ╚═╝╚═╝        ╚═╝    ╚═════╝ ╚═════╝  ╚═════╝  ╚═════╝╚═╝  ╚═╝
"""


def supports_color(stream):
    if os.environ.get("NO_COLOR") is not None:
        return False
    if os.environ.get("TERM") == "dumb":
        return False
    if os.name == "nt":
        return False
    try:
        return stream.isatty()
    except Exception:
        return False


def paint(text, code, stream=sys.stdout):
    if not supports_color(stream):
        return text
    return f"\x1b[{code}m{text}\x1b[0m"


def info(message):
    print(f"{paint('[+]', '1;32', sys.stderr)} {message}", file=sys.stderr)


def warn(message):
    print(f"{paint('[!]', '1;33', sys.stderr)} {message}", file=sys.stderr)


def die(message):
    print(f"{paint('[!]', '1;31', sys.stderr)} {message}", file=sys.stderr)
    raise SystemExit(1)


def print_banner():
    stream = sys.stdout
    for line in BANNER.strip("\n").splitlines():
        print(paint(line, "1;36", stream))
    print(
        f"{paint('[+]', '1;32', stream)} "
        f"{paint('taptoduck', '1;36', stream)} - record keystrokes, "
        "generate a Ducky Script"
    )
    print(paint("    " + "-" * 66, "2", stream))
    stream.flush()


def combo_prefix(mods):
    return [name for key, name in COMBO_ORDER if mods.get(key)]


def format_combo(mods, key_token):
    return " ".join(combo_prefix(mods) + [key_token])


def is_ascii_printable(ch):
    return isinstance(ch, str) and len(ch) == 1 and 0x20 <= ord(ch) <= 0x7E


def is_unsupported_non_ascii(ch):
    if not isinstance(ch, str) or not ch:
        return False
    if not any(ord(c) > 0x7E for c in ch):
        return False
    return all(ord(c) >= 0x20 and ord(c) != 0x7F for c in ch)


def format_key(key, mods):
    name = getattr(key, "name", None)
    ch = getattr(key, "char", None)

    if name in MODIFIER_NAMES:
        return None

    has_combo_mod = bool(mods.get("ctrl") or mods.get("alt") or mods.get("gui"))

    if name == "space":
        if has_combo_mod:
            return ("line", format_combo(mods, "SPACE"))
        return ("char", " ")

    if name in SPECIAL_KEYS:
        token = SPECIAL_KEYS[name]
        if combo_prefix(mods):
            return ("line", format_combo(mods, token))
        return ("line", token)

    if ch is None:
        return None

    if ch in ("\r", "\n"):
        return ("line", format_combo(mods, "ENTER") if combo_prefix(mods) else "ENTER")
    if ch == "\t":
        return ("line", format_combo(mods, "TAB") if combo_prefix(mods) else "TAB")

    if has_combo_mod:
        base = ch
        if len(ch) == 1 and 1 <= ord(ch) <= 26:
            base = chr(ord(ch) + 96)
        elif ch == "\x1b":
            base = "ESCAPE"
        elif mods.get("shift") and ch in US_SHIFT_TO_BASE:
            base = US_SHIFT_TO_BASE[ch]
        if base == "ESCAPE":
            return ("line", format_combo(mods, "ESCAPE"))
        if is_ascii_printable(base):
            if base.isalpha():
                base = base.lower()
            return ("line", format_combo(mods, base))
        if is_unsupported_non_ascii(base):
            return ("skip", ch)
        return None

    if is_ascii_printable(ch):
        return ("char", ch)
    if is_unsupported_non_ascii(ch):
        return ("skip", ch)
    return None


def key_identity(key):
    name = getattr(key, "name", None)
    if name is not None:
        return ("name", name)
    return ("key", getattr(key, "vk", None), getattr(key, "char", None))


class DuckyRecorder:
    def __init__(
        self,
        start_delay_ms=DEFAULT_START_DELAY_MS,
        command_delay_ms=DEFAULT_COMMAND_DELAY_MS,
        max_string_len=MAX_STRING_LEN,
    ):
        self.lines = []
        self.pending = []
        self.start_delay_ms = start_delay_ms
        self.command_delay_ms = command_delay_ms
        self.max_string_len = max_string_len
        self.mods = {mod: False for mod in MOD_KEYS}
        self._mod_keys = {mod: set() for mod in MOD_KEYS}
        self._keys_down = set()
        self._last_release = {}
        self._gui_candidate = False
        self._gui_used = False
        self.skipped_chars = []
        self.target_caps_lock = False

    def flush(self):
        if not self.pending:
            return
        text = "".join(self.pending)
        self.pending.clear()
        limit = self.max_string_len if self.max_string_len and self.max_string_len > 0 else len(text)
        for start in range(0, len(text), limit):
            self.lines.append("STRING " + text[start:start + limit])

    def apply(self, action):
        if action is None:
            return
        kind, value = action
        if kind == "char":
            ch = value
            if self.target_caps_lock and len(ch) == 1 and ch.isalpha():
                ch = ch.swapcase()
            self.pending.append(ch)
        elif kind == "line":
            self.flush()
            self.lines.append(value)
            if value == "CAPSLOCK":
                self.target_caps_lock = not self.target_caps_lock
        elif kind == "skip":
            self.skipped_chars.append(value)

    def on_press(self, key):
        name = getattr(key, "name", None)
        if name == "f9":
            self.flush()
            return False
        mod = MODIFIER_NAMES.get(name)
        kid = key_identity(key)
        if mod:
            keys = self._mod_keys[mod]
            was_empty = not keys
            keys.add(kid)
            self.mods[mod] = True
            if mod == "gui" and was_empty:
                self._gui_candidate = True
                self._gui_used = False
            return None
        if self.mods.get("gui"):
            self._gui_used = True
        if kid in self._keys_down:
            return None
        now = time.monotonic()
        last_release = self._last_release.get(kid)
        self._keys_down.add(kid)
        if last_release is not None and now - last_release < PYNPUT_REPEAT_RELEASE_GAP:
            return None
        self.apply(format_key(key, self.mods))
        return None

    def on_release(self, key):
        name = getattr(key, "name", None)
        kid = key_identity(key)
        mod = MODIFIER_NAMES.get(name)
        if mod:
            keys = self._mod_keys[mod]
            keys.discard(kid)
            self.mods[mod] = bool(keys)
            if mod == "gui" and not keys:
                if self._gui_candidate and not self._gui_used:
                    self.apply(("line", "GUI"))
                self._gui_candidate = False
                self._gui_used = False
            return
        self._keys_down.discard(kid)
        self._last_release[kid] = time.monotonic()

    def script(self):
        self.flush()
        if not self.lines:
            return ""
        output = []
        if self.start_delay_ms > 0:
            output.append(f"DELAY {int(self.start_delay_ms)}")
        for index, line in enumerate(self.lines):
            output.append(line)
            if (
                self.command_delay_ms > 0
                and not line.startswith("STRING ")
                and index < len(self.lines) - 1
            ):
                output.append(f"DELAY {int(self.command_delay_ms)}")
        return "\n".join(output) + "\n"


def build_evdev_tables(ecodes):
    chars = {}
    for letter in "abcdefghijklmnopqrstuvwxyz":
        chars[getattr(ecodes, "KEY_" + letter.upper())] = (letter, letter.upper())

    shift_digits = {
        "1": "!",
        "2": "@",
        "3": "#",
        "4": "$",
        "5": "%",
        "6": "^",
        "7": "&",
        "8": "*",
        "9": "(",
        "0": ")",
    }
    for digit, shifted in shift_digits.items():
        chars[getattr(ecodes, "KEY_" + digit)] = (digit, shifted)
    for i in range(10):
        chars[getattr(ecodes, "KEY_KP" + str(i))] = (str(i), str(i))
    keypad_chars = {
        "KEY_KPPLUS": ("+", "+"),
        "KEY_KPMINUS": ("-", "-"),
        "KEY_KPASTERISK": ("*", "*"),
        "KEY_KPSLASH": ("/", "/"),
        "KEY_KPDOT": (".", "."),
        "KEY_KPCOMMA": (",", ","),
        "KEY_KPEQUAL": ("=", "="),
    }
    for attr, pair in keypad_chars.items():
        code = getattr(ecodes, attr, None)
        if code is not None:
            chars[code] = pair

    pairs = {
        "KEY_GRAVE": ("`", "~"),
        "KEY_MINUS": ("-", "_"),
        "KEY_EQUAL": ("=", "+"),
        "KEY_LEFTBRACE": ("[", "{"),
        "KEY_RIGHTBRACE": ("]", "}"),
        "KEY_BACKSLASH": ("\\", "|"),
        "KEY_SEMICOLON": (";", ":"),
        "KEY_APOSTROPHE": ("'", '"'),
        "KEY_COMMA": (",", "<"),
        "KEY_DOT": (".", ">"),
        "KEY_SLASH": ("/", "?"),
    }
    for attr, pair in pairs.items():
        code = getattr(ecodes, attr, None)
        if code is not None:
            chars[code] = pair

    special_attrs = {
        "space": ["KEY_SPACE"],
        "enter": ["KEY_ENTER", "KEY_KPENTER"],
        "tab": ["KEY_TAB"],
        "backspace": ["KEY_BACKSPACE"],
        "delete": ["KEY_DELETE"],
        "insert": ["KEY_INSERT"],
        "esc": ["KEY_ESC"],
        "up": ["KEY_UP"],
        "down": ["KEY_DOWN"],
        "left": ["KEY_LEFT"],
        "right": ["KEY_RIGHT"],
        "home": ["KEY_HOME"],
        "end": ["KEY_END"],
        "page_up": ["KEY_PAGEUP"],
        "page_down": ["KEY_PAGEDOWN"],
        "caps_lock": ["KEY_CAPSLOCK"],
        "num_lock": ["KEY_NUMLOCK"],
        "print_screen": ["KEY_SYSRQ"],
        "scroll_lock": ["KEY_SCROLLLOCK"],
        "pause": ["KEY_PAUSE"],
        "menu": ["KEY_COMPOSE"],
    }
    for n in (1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12):
        special_attrs["f" + str(n)] = ["KEY_F" + str(n)]
    special = {}
    for name, attrs in special_attrs.items():
        for attr in attrs:
            code = getattr(ecodes, attr, None)
            if code is not None:
                special[code] = name

    mod_attrs = {
        "KEY_LEFTCTRL": "ctrl",
        "KEY_RIGHTCTRL": "ctrl",
        "KEY_LEFTSHIFT": "shift",
        "KEY_RIGHTSHIFT": "shift",
        "KEY_LEFTALT": "alt",
        "KEY_RIGHTALT": "alt",
        "KEY_LEFTMETA": "gui",
        "KEY_RIGHTMETA": "gui",
    }
    mods_map = {}
    for attr, mod in mod_attrs.items():
        code = getattr(ecodes, attr, None)
        if code is not None:
            mods_map[code] = mod

    return chars, special, mods_map, ecodes.KEY_F9


class XkbRuleNames(ctypes.Structure):
    _fields_ = [
        ("rules", ctypes.c_char_p),
        ("model", ctypes.c_char_p),
        ("layout", ctypes.c_char_p),
        ("variant", ctypes.c_char_p),
        ("options", ctypes.c_char_p),
    ]


class XkbTranslator:
    def __init__(self, layout="us", variant=None):
        lib = None
        for name in ("libxkbcommon.so.0", "libxkbcommon.so"):
            try:
                lib = ctypes.CDLL(name)
                break
            except OSError:
                continue
        if lib is None:
            raise OSError("libxkbcommon not available")
        self.lib = lib
        self.lib.xkb_context_new.argtypes = [ctypes.c_int]
        self.lib.xkb_context_new.restype = ctypes.c_void_p
        self.lib.xkb_keymap_new_from_names.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(XkbRuleNames),
            ctypes.c_int,
        ]
        self.lib.xkb_keymap_new_from_names.restype = ctypes.c_void_p
        self.lib.xkb_state_new.argtypes = [ctypes.c_void_p]
        self.lib.xkb_state_new.restype = ctypes.c_void_p
        self.lib.xkb_state_update_key.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_int,
        ]
        self.lib.xkb_state_update_key.restype = ctypes.c_int
        self.lib.xkb_state_key_get_utf8.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.c_size_t,
        ]
        self.lib.xkb_state_key_get_utf8.restype = ctypes.c_int
        self.lib.xkb_state_mod_name_is_active.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_int,
        ]
        self.lib.xkb_state_mod_name_is_active.restype = ctypes.c_int
        self.lib.xkb_keymap_mod_get_index.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        self.lib.xkb_keymap_mod_get_index.restype = ctypes.c_uint32
        self.lib.xkb_state_update_mask.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
        ]
        self.lib.xkb_state_update_mask.restype = ctypes.c_int

        self.context = self.lib.xkb_context_new(0)
        if not self.context:
            raise RuntimeError("could not create XKB context")
        names = XkbRuleNames(
            b"evdev",
            b"pc105",
            layout.encode() if layout else None,
            variant.encode() if variant else None,
            None,
        )
        self.keymap = self.lib.xkb_keymap_new_from_names(
            self.context, ctypes.byref(names), 0
        )
        if not self.keymap:
            raise RuntimeError("could not compile XKB keymap")
        self.state = self.lib.xkb_state_new(self.keymap)
        if not self.state:
            raise RuntimeError("could not create XKB state")
        self.buffer = ctypes.create_string_buffer(64)
        self.lock_index = self.lib.xkb_keymap_mod_get_index(self.keymap, b"Lock")
        self.num_index = self.lib.xkb_keymap_mod_get_index(self.keymap, b"Mod2")

    def set_locks(self, caps_lock=False, num_lock=False):
        locked = 0
        if caps_lock and self.lock_index != 0xFFFFFFFF:
            locked |= 1 << self.lock_index
        if num_lock and self.num_index != 0xFFFFFFFF:
            locked |= 1 << self.num_index
        self.lib.xkb_state_update_mask(self.state, 0, 0, locked, 0, 0, 0)

    def update_key(self, evdev_code, value):
        if value not in (0, 1):
            return
        self.lib.xkb_state_update_key(self.state, evdev_code + 8, value)

    def mod_active(self, name):
        return self.lib.xkb_state_mod_name_is_active(
            self.state, name.encode(), 8
        ) > 0

    def char_for(self, evdev_code):
        count = self.lib.xkb_state_key_get_utf8(
            self.state, evdev_code + 8, self.buffer, len(self.buffer)
        )
        if count <= 0:
            return None
        try:
            return self.buffer.raw[:count].decode("utf-8")
        except UnicodeDecodeError:
            return None


def detect_xkb_layout(layout=None, variant=None):
    if layout:
        return layout, variant
    layout = os.environ.get("XKB_DEFAULT_LAYOUT") or None
    variant = variant or os.environ.get("XKB_DEFAULT_VARIANT") or None
    if not layout:
        try:
            result = subprocess.run(
                ["setxkbmap", "-query"],
                capture_output=True,
                text=True,
                timeout=1.0,
            )
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    key, sep, value = line.partition(":")
                    if not sep:
                        continue
                    key = key.strip()
                    value = value.strip()
                    if key == "layout" and value:
                        layout = value.split(",")[0].strip() or None
                    elif key == "variant" and value and not variant:
                        variant = value.split(",")[0].strip() or None
        except Exception:
            pass
    return layout or "us", variant


def make_xkb_translator(layout=None, variant=None):
    resolved_layout, resolved_variant = detect_xkb_layout(layout, variant)
    try:
        return (
            XkbTranslator(resolved_layout, resolved_variant),
            resolved_layout,
            resolved_variant,
        )
    except Exception:
        return None, resolved_layout, resolved_variant


class EvdevHandler:
    def __init__(
        self,
        recorder,
        tables,
        translator=None,
        initial_caps=False,
        initial_num=False,
        right_alt_code=None,
    ):
        self.recorder = recorder
        self.chars, self.special, self.mods_map, self.stop_code = tables
        self.translator = translator
        self.right_alt_code = right_alt_code
        self.caps_lock = bool(initial_caps)
        self.mod_keys = {mod: set() for mod in MOD_KEYS}
        self.mod_for_key = {}
        self.key_down = {}
        self.xkb_down = {}
        self.recent_presses = {}
        self.gui_candidate = False
        self.gui_used = False
        if self.translator is not None:
            self.translator.set_locks(initial_caps, initial_num)

    def _sync_mods(self):
        for mod in MOD_KEYS:
            self.recorder.mods[mod] = bool(self.mod_keys[mod])

    def _handle_mod(self, path, code, value, default_mod):
        key_id = (path, code)
        if value == 1:
            mod = default_mod
            if (
                code == self.right_alt_code
                and self.translator is not None
                and self.translator.mod_active("Mod5")
            ):
                mod = "altgr"
            if key_id in self.mod_for_key:
                mod = self.mod_for_key[key_id]
                self.mod_keys[mod].add(key_id)
                self._sync_mods()
                return True
            was_empty = not self.mod_keys[mod]
            self.mod_for_key[key_id] = mod
            self.mod_keys[mod].add(key_id)
            if mod == "gui" and was_empty:
                self.gui_candidate = True
                self.gui_used = False
            self._sync_mods()
        elif value == 0:
            mod = self.mod_for_key.pop(key_id, default_mod)
            self.mod_keys[mod].discard(key_id)
            self._sync_mods()
            if mod == "gui" and not self.mod_keys["gui"]:
                if self.gui_candidate and not self.gui_used:
                    self.recorder.apply(("line", "GUI"))
                self.gui_candidate = False
                self.gui_used = False
        return True

    def device_removed(self, path):
        for code in list(self.key_down):
            paths = self.key_down[code]
            paths.discard(path)
            if not paths:
                del self.key_down[code]
        for code in list(self.xkb_down):
            paths = self.xkb_down[code]
            paths.discard(path)
            if not paths:
                del self.xkb_down[code]
                if self.translator is not None:
                    self.translator.update_key(code, 0)
        removed_mods = []
        for key_id in list(self.mod_for_key):
            if key_id[0] != path:
                continue
            mod = self.mod_for_key.pop(key_id)
            self.mod_keys[mod].discard(key_id)
            removed_mods.append(mod)
        self._sync_mods()
        if "gui" in removed_mods and not self.mod_keys["gui"]:
            self.gui_candidate = False
            self.gui_used = False

    def handle(self, path, event):
        code, value = event.code, event.value
        if self.translator is not None and value in (0, 1):
            if value == 1:
                paths = self.xkb_down.setdefault(code, set())
                was_empty = not paths
                paths.add(path)
                if was_empty:
                    self.translator.update_key(code, 1)
            else:
                paths = self.xkb_down.get(code)
                if paths is not None:
                    paths.discard(path)
                    if not paths:
                        del self.xkb_down[code]
                        self.translator.update_key(code, 0)
        mod = self.mods_map.get(code)
        if mod:
            return self._handle_mod(path, code, value, mod)
        if value == 0:
            down = self.key_down.get(code)
            if down is not None:
                down.discard(path)
                if not down:
                    del self.key_down[code]
            return True
        if value != 1:
            return True

        down = self.key_down.get(code)
        now = time.monotonic()
        if down:
            if path in down:
                down.discard(path)
                if not down:
                    del self.key_down[code]
            else:
                return True
        recent = self.recent_presses.get(code)
        if recent is not None:
            last_time, last_path = recent
            if last_path != path and now - last_time < 0.05:
                return True
        self.key_down.setdefault(code, set()).add(path)
        self.recent_presses[code] = (now, path)

        if self.recorder.mods.get("gui"):
            self.gui_used = True
        if code == self.stop_code:
            self.recorder.flush()
            return False

        name = self.special.get(code)
        if name is not None:
            if name == "caps_lock" and self.translator is None:
                self.caps_lock = not self.caps_lock
            action = format_key(
                SimpleNamespace(name=name, char=None), self.recorder.mods
            )
        else:
            ch = None
            if self.translator is not None:
                ch = self.translator.char_for(code)
            elif code in self.chars:
                base, shifted = self.chars[code]
                mods = self.recorder.mods
                if mods.get("ctrl") or mods.get("alt") or mods.get("gui"):
                    ch = base
                elif base.isalpha():
                    upper = bool(mods.get("shift")) != self.caps_lock
                    ch = base.upper() if upper else base
                else:
                    ch = shifted if mods.get("shift") else base
            if ch is None:
                return True
            action = format_key(
                SimpleNamespace(name=None, char=ch), self.recorder.mods
            )
        self.recorder.apply(action)
        return True


def read_keyboard_leds(devices, ecodes):
    caps = False
    num = False
    for device in devices:
        try:
            leds = device.leds()
        except Exception:
            continue
        try:
            if ecodes.LED_CAPSL in leds:
                caps = True
            if ecodes.LED_NUML in leds:
                num = True
        except TypeError:
            continue
    return caps, num


def run_evdev(recorder, layout=None, variant=None):
    if not sys.platform.startswith("linux"):
        die(
            "The evdev backend is only available on Linux. "
            "Use --backend pynput on Windows/macOS."
        )
    try:
        import evdev
        from evdev import ecodes
    except ImportError:
        die(
            "evdev is not installed. Install requirements with: "
            "pip install -r requirements.txt"
        )

    tables = build_evdev_tables(ecodes)
    translator, resolved_layout, resolved_variant = make_xkb_translator(
        layout, variant
    )
    if translator is None:
        warn("libxkbcommon unavailable; using built-in US QWERTY mapping.")
    elif resolved_layout.split(",")[0] != "us":
        info(
            f"Using XKB layout '{resolved_layout}'; Ducky Script STRING "
            "playback assumes a US layout on the target."
        )

    devices = []
    denied = 0
    for path in sorted(glob.glob("/dev/input/event*")):
        try:
            device = evdev.InputDevice(path)
        except PermissionError:
            denied += 1
            continue
        except OSError:
            continue
        keys = device.capabilities(absinfo=False).get(ecodes.EV_KEY, [])
        if (
            ecodes.KEY_A in keys
            and ecodes.KEY_Z in keys
            and ecodes.KEY_ENTER in keys
        ):
            devices.append(device)
        else:
            device.close()

    if not devices:
        if denied:
            die(
                "Cannot read /dev/input/event* (permission denied).\n"
                "    Add your user to the 'input' group and re-login, or run as root\n"
                "    with an evdev-capable Python and: --backend evdev"
            )
        die("No keyboard input devices found.")

    initial_caps, initial_num = read_keyboard_leds(devices, ecodes)
    handler = EvdevHandler(
        recorder,
        tables,
        translator=translator,
        initial_caps=initial_caps,
        initial_num=initial_num,
        right_alt_code=getattr(ecodes, "KEY_RIGHTALT", None),
    )

    names = ", ".join(device.name for device in devices)
    info(f"Recording keystrokes from: {names}")
    info("Press F9 to stop. Focus an empty text area while typing.")

    try:
        while devices:
            readable, _, _ = select.select(devices, [], [], 0.5)
            stop = False
            for device in readable:
                try:
                    events = device.read()
                except OSError:
                    devices.remove(device)
                    handler.device_removed(device.path)
                    try:
                        device.close()
                    except OSError:
                        pass
                    continue
                for event in events:
                    if event.type != ecodes.EV_KEY:
                        continue
                    if not handler.handle(device.path, event):
                        stop = True
                        break
                if stop:
                    break
            if stop:
                break
    except KeyboardInterrupt:
        pass
    finally:
        recorder.flush()
        for device in devices:
            try:
                device.close()
            except OSError:
                pass
    if not devices:
        warn("All input devices were disconnected.")


def run_pynput(recorder):
    try:
        from pynput import keyboard
    except ImportError:
        die("pynput is not installed. Run: pip install pynput")

    info("Recording keystrokes... Press F9 to stop.")
    try:
        with keyboard.Listener(
            on_press=recorder.on_press, on_release=recorder.on_release
        ) as listener:
            listener.join()
    except KeyboardInterrupt:
        pass


ANSI_ESCAPE_RE = re.compile(r"(?:\x1b|\^\[)\[[0-9;?]*[ -/]*[@-~]")


def flush_terminal_input():
    if os.name == "nt":
        try:
            import msvcrt

            while msvcrt.kbhit():
                msvcrt.getwch()
        except Exception:
            pass
        return
    try:
        import termios

        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    except Exception:
        pass


def clean_filename(raw):
    raw = ANSI_ESCAPE_RE.sub("", raw)
    return "".join(ch for ch in raw if ch.isprintable()).strip()


def detect_wayland_session():
    if not sys.platform.startswith("linux"):
        return False
    if (
        os.environ.get("XDG_SESSION_TYPE") == "wayland"
        or bool(os.environ.get("WAYLAND_DISPLAY"))
    ):
        return True
    sudo_uid = os.environ.get("SUDO_UID")
    if sudo_uid:
        runtime = Path(f"/run/user/{sudo_uid}")
        try:
            return any(runtime.glob("wayland-*"))
        except OSError:
            return False
    return False


def prompt_output_path(directory):
    if os.name != "nt" and sys.stdout.isatty():
        sys.stdout.write("\r\x1b[2K")
        sys.stdout.flush()
    try:
        while True:
            name = clean_filename(
                input("[+] Save Duckyscript as [duckyscript.txt]: ")
            )
            name = Path(name).name if name else "duckyscript.txt"
            if not name or name in (".", ".."):
                name = "duckyscript.txt"
            if not Path(name).suffix:
                name += ".txt"
            output = directory / name
            if output.is_dir():
                warn(f"{name} is a directory, choose another name.")
                continue
            if not output.exists():
                return output
            answer = clean_filename(
                input(f"[!] {name} exists. Overwrite? [y/N]: ")
            ).lower()
            if answer in ("y", "yes"):
                return output
    except (EOFError, KeyboardInterrupt):
        print()
        warn("Save cancelled.")
        return None


def ensure_runtime():
    required = (
        ("evdev", "pynput")
        if sys.platform.startswith("linux")
        else ("pynput",)
    )
    if all(importlib.util.find_spec(name) is not None for name in required):
        return
    if os.environ.get("KEYBOARD_TO_DUCKYS_REEXEC") == "1":
        return
    root = Path(__file__).resolve().parent
    candidates = [
        Path.home() / ".venvs/pynput/bin/python",
        Path.home() / ".venvs/pynput/Scripts/python.exe",
        root / ".venv/bin/python",
        root / "venv/bin/python",
        root / ".venv/Scripts/python.exe",
        root / "venv/Scripts/python.exe",
    ]
    current = Path(sys.executable).resolve()
    for candidate in candidates:
        try:
            if not candidate.exists() or candidate.resolve() == current:
                continue
            os.environ["KEYBOARD_TO_DUCKYS_REEXEC"] = "1"
            os.execv(
                str(candidate),
                [str(candidate), str(Path(__file__).resolve()), *sys.argv[1:]],
            )
        except OSError:
            continue


def main():
    ensure_runtime()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="output file (skips the filename prompt)",
    )
    parser.add_argument(
        "--backend",
        choices=("auto", "evdev", "pynput"),
        default="auto",
        help=(
            "input backend (default: auto; evdev on Linux Wayland, "
            "pynput on X11/Windows/macOS)"
        ),
    )
    parser.add_argument(
        "--start-delay",
        type=int,
        default=DEFAULT_START_DELAY_MS,
        metavar="MS",
        help="initial DELAY in milliseconds (default: 1000; 0 to disable)",
    )
    parser.add_argument(
        "--command-delay",
        type=int,
        default=DEFAULT_COMMAND_DELAY_MS,
        metavar="MS",
        help="DELAY after each standalone command in ms (default: 150; 0 disables)",
    )
    parser.add_argument(
        "--layout",
        default=None,
        metavar="LAYOUT",
        help=(
            "XKB layout for Linux evdev character mapping "
            "(default: auto-detect, fallback us)"
        ),
    )
    parser.add_argument(
        "--variant",
        default=None,
        metavar="VARIANT",
        help="XKB variant for evdev character mapping",
    )
    args = parser.parse_args()
    print_banner()

    recorder = DuckyRecorder(
        start_delay_ms=args.start_delay,
        command_delay_ms=args.command_delay,
    )
    backend = args.backend
    if backend == "auto":
        backend = "evdev" if detect_wayland_session() else "pynput"
    info(f"Using backend: {backend}")

    if backend == "evdev":
        run_evdev(recorder, layout=args.layout, variant=args.variant)
    else:
        run_pynput(recorder)

    if recorder.skipped_chars:
        sample = "".join(recorder.skipped_chars[:10])
        warn(
            f"Skipped {len(recorder.skipped_chars)} unsupported "
            f"non-ASCII character(s): {sample!r}"
        )

    flush_terminal_input()
    script_dir = Path(__file__).resolve().parent
    if args.output:
        output = Path(args.output).expanduser()
        if output.is_dir():
            die(f"Output path is a directory: {output}")
    else:
        output = prompt_output_path(script_dir)
        if output is None:
            return

    script = recorder.script()
    output.write_text(script, encoding="utf-8")
    info(f"Wrote {len(script.splitlines())} Ducky Script lines to {output}")


if __name__ == "__main__":
    main()
