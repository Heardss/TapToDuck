# TapToDuck

[![TapToDuck CI](https://github.com/Heardss/TapToDuck/actions/workflows/ci.yml/badge.svg)](https://github.com/Heardss/TapToDuck/actions/workflows/ci.yml)

Repository: [https://github.com/Heardss/TapToDuck](https://github.com/Heardss/TapToDuck)

```text
████████╗ █████╗ ██████╗ ████████╗ ██████╗ ██████╗ ██╗   ██╗ ██████╗██╗  ██╗
╚══██╔══╝██╔══██╗██╔══██╗╚══██╔══╝██╔═══██╗██╔══██╗██║   ██║██╔════╝██║ ██╔╝
   ██║   ███████║██████╔╝   ██║   ██║   ██║██║  ██║██║   ██║██║     █████╔╝
   ██║   ██╔══██║██╔═══╝    ██║   ██║   ██║██║  ██║██║   ██║██║     ██╔═██╗
   ██║   ██║  ██║██║        ██║   ╚██████╔╝██████╔╝╚██████╔╝╚██████╗██║  ██╗
   ╚═╝   ╚═╝  ╚═╝╚═╝        ╚═╝    ╚═════╝ ╚═════╝  ╚═════╝  ╚═════╝╚═╝  ╚═╝
```

**taptoduck** records your local keyboard input and converts it into a
Rubber Ducky-compatible Ducky Script payload. Type or paste what you want,
press **F9** to stop, and save the generated script.

> Only use taptoduck on machines you own or are authorized to test.

## Features

- Works on **Linux (Wayland and X11)**, **Windows**, and **macOS**
- Records normal typing as Ducky Script `STRING` lines
- Converts special keys and shortcuts to Ducky Script commands
  (`ENTER`, `TAB`, `ESCAPE`, `F1`–`F12`, `GUI r`, `CTRL c`, etc.)
- Automatically adds an initial `DELAY` and short delays between commands
- Supports multiple keyboards and devices on Linux
- Optional keyboard-layout-aware character mapping on Linux via XKB
- ASCII banner, colored status messages, and `[+]` progress indicators
- Skips unsupported non-ASCII characters with a warning

## Requirements

- Python 3.8 or newer
- `pynput` (all platforms)
- `evdev` (Linux only)
- `python-xlib` (Linux X11 dependency for `pynput`)

The included `requirements.txt` uses platform markers, so the Linux-only
packages are skipped on Windows and macOS:

```txt
pynput>=1.7
evdev>=1.3; sys_platform == "linux"
python-xlib>=0.17; sys_platform == "linux"
```

## Installation

### 1. Get the files

Clone the repository:

```sh
git clone https://github.com/Heardss/TapToDuck.git
cd TapToDuck
```

Or download the repository ZIP from GitHub and extract it.

You need at least `taptoduck.py` and `requirements.txt`.

### 2. Create a virtual environment and install dependencies

**Linux / macOS:**

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell or cmd):**

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

If `python` is not found on Windows, try `py -3` instead.

### 3. Platform setup

#### Linux (all distributions)

Optional: install `libxkbcommon` for automatic XKB keyboard-layout mapping.
Without it, taptoduck falls back to a built-in US QWERTY mapping.

```sh
# Arch
sudo pacman -S libxkbcommon

# Debian / Ubuntu
sudo apt install libxkbcommon0

# Fedora
sudo dnf install libxkbcommon
```

On **Wayland**, the `evdev` backend reads from `/dev/input/event*`. Add your
user to the `input` group, then log out and back in:

```sh
sudo usermod -aG input "$USER"
```

If you use Arch Linux, you can also install the system packages instead of pip:

```sh
sudo pacman -S python-evdev python-pynput python-xlib
```

On **X11**, the `pynput` backend is used and `$DISPLAY` must be set.

> Do not run the script with `sudo python3`: sudo can strip Wayland
> environment variables and may use a different Python installation. Prefer
> adding your user to the `input` group.

#### Windows

- Install Python 3 from <https://www.python.org/downloads/> and enable
  **Add python.exe to PATH**.
- No special permissions are usually required.
- The `pynput` backend is selected automatically.

#### macOS

- Install Python 3 and the requirements above.
- Grant **Accessibility** permission to Terminal/iTerm in
  **System Settings → Privacy & Security → Accessibility**.
- The `pynput` backend is selected automatically.

## Usage

From the project folder, with your virtual environment activated:

```sh
# Linux / macOS
python3 taptoduck.py

# Windows
python taptoduck.py
```

What happens:

1. The taptoduck banner and backend status are printed.
2. Recording starts. Focus an empty text area/editor and type the keystrokes
   you want in the payload. Keystrokes still go to the focused window.
3. Press **F9** to stop recording.
4. When prompted, enter a filename (default: `duckyscript.txt`). The file is
   saved next to `taptoduck.py`. Existing files ask for overwrite confirmation.
5. Check the saved `.txt` file and review it before using it on any device.

### Save directly without the filename prompt

```sh
python3 taptoduck.py -o payload.txt
```

Relative output paths are resolved from your current working directory. If the
path is a directory, taptoduck exits with an error.

### Examples

```sh
# Record with defaults and prompt for a filename
python3 taptoduck.py

# Save directly to a file
python3 taptoduck.py -o my_payload.txt

# Longer startup delay (5 seconds) and shorter delay between commands
python3 taptoduck.py --start-delay 5000 --command-delay 100

# No delays at all
python3 taptoduck.py --start-delay 0 --command-delay 0

# Force a backend (Linux)
python3 taptoduck.py --backend evdev --layout de
python3 taptoduck.py --backend pynput
```

## Command-line options

| Option | Description |
| --- | --- |
| `-o`, `--output FILE` | Write output to `FILE` and skip the filename prompt |
| `--backend auto\|evdev\|pynput` | Input backend. Default `auto`: `evdev` on Linux Wayland, `pynput` on Linux X11, Windows, and macOS |
| `--start-delay MS` | Initial delay written to the Ducky Script. Default `1000` ms; use `0` to disable |
| `--command-delay MS` | Delay inserted after standalone commands. Default `150` ms; use `0` to disable |
| `--layout LAYOUT` | XKB layout for Linux `evdev` character mapping (default: auto-detect, fallback `us`) |
| `--variant VARIANT` | XKB variant for Linux `evdev` character mapping |

## Example output

Recording `GUI r`, typing `cmd`, and pressing Enter produces a Ducky Script
similar to:

```text
DELAY 1000
GUI r
DELAY 150
STRING cmd
ENTER
```

`DELAY 150` is inserted after non-`STRING` commands (except the final line) by
default. Long strings are split into chunks of up to 128 characters, which is
safer for many Ducky Script interpreters.

## Backends

| Platform | Default backend | How it reads input |
| --- | --- | --- |
| Linux Wayland | `evdev` | Reads `/dev/input/event*` directly and maps keys using XKB when available |
| Linux X11 | `pynput` | Uses X11 through `pynput` / `python-xlib` |
| Windows | `pynput` | Uses the Windows keyboard listener from `pynput` |
| macOS | `pynput` | Uses the macOS keyboard listener from `pynput` (requires Accessibility permission) |

You can override the automatic choice with `--backend`.

## Notes and limitations

- Ducky Script `STRING` playback assumes a **US keyboard layout** on the target
  device. Characters outside ASCII are skipped with a warning because they
  cannot be represented reliably in standard Ducky Script.
- On Linux `evdev`, the current XKB layout is used to translate keys into
  characters when `libxkbcommon` is available. Without it, the built-in US
  QWERTY mapping is used, which may produce different characters on non-US
  layouts.
- Standalone modifier keys such as Super/Windows/Command produce `GUI`.
  Combinations such as `GUI r` are recorded as a single command.
- Saving uses a default `.txt` extension if you do not provide one.
- The script assumes F9 is available to stop recording. F9's terminal escape
  sequence is ignored when cleaning the filename.
- If the active Python lacks the required packages, taptoduck tries to
  re-execute itself with an existing local `.venv`/`venv` or
  `~/.venvs/pynput` environment when one is present.

## Troubleshooting

### Linux: permission denied for `/dev/input/event*`

Add your user to the `input` group and log out/in:

```sh
sudo usermod -aG input "$USER"
```

Then verify:

```sh
id | grep input
```

### Linux: warnings about `libxkbcommon`

Install the package for your distribution (see above) or ignore the warning
to use the built-in US layout fallback.

### macOS: no keys are recorded

Open **System Settings → Privacy & Security → Accessibility** and enable the
terminal application you are using, then restart the terminal.

### Windows: `python3` is not recognized

Use `python` or `py -3` instead:

```powershell
python taptoduck.py
```

### Wayland: wrong characters or only some devices are recorded

Make sure your user is in the `input` group, re-login, and check the device
list printed by taptoduck. For a manually selected layout, try:

```sh
python3 taptoduck.py --backend evdev --layout de
```

## Project files

- `taptoduck.py` — main recorder and Ducky Script generator
- `requirements.txt` — Python dependencies with platform markers
- `README.md` — documentation and usage instructions
