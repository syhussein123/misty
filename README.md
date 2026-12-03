# Misty Window Display

A Misty II robot that sits behind a window, notices when someone stands in front of it, and invites them to hold up an AR card. Each card starts one activity.

## How It Works

1. Misty detects a person in view using her object detector (label `person`).
2. After the person has been in view for a short dwell time, Misty greets them and explains the choices.
3. The visitor holds an AR card up to the glass:

   | Card | Activity |
   |------|----------|
   | 1    | Dance    |
   | 2    | Song     |
   | 3    | Joke     |

4. After each activity, Misty asks whether the visitor wants another card.
5. When the visitor leaves, Misty resets quietly.

## Requirements

- macOS
- Python 3.13 (installed with Homebrew)
- A Misty II on the same Wi-Fi network as your computer
- Printed AR cards (see [AR Cards](#ar-cards))

## Setup

Clone the repository and fetch the Misty SDK, which is a git submodule:

```bash
git clone https://github.com/syhussein123/misty.git
cd misty
git submodule update --init --recursive
```

Create a virtual environment with Python 3.13 and install the dependencies:

```bash
/opt/homebrew/bin/python3.13 -m venv .venv
source .venv/bin/activate
python --version
pip install requests "websocket-client==0.57.0" yapf
```

`python --version` should print `3.13.x`.

## Connect to Misty

Misty's IP address changes when she joins a different network. Find her current address on her screen, or in your router's device list.

Check that your computer can reach her:

```bash
ping -c 4 MISTY_IP
```

Replies mean the connection works. If you see timeouts, confirm both devices are on the same network.

Then set the address in `misty.py` and `music.py`. Search for `Robot(` and replace the address in each line.

## Generate Command Files

Run this once per robot, and again after a Misty firmware update:

```bash
PYTHONPATH=Python-SDK python3 -c 'from mistyPy.GenerateRobot import RobotGenerator; RobotGenerator("MISTY_IP")'
```

This writes `RobotCommands.py` and `Events.py` inside the SDK folder. Do not commit changes inside `Python-SDK/`.

## Run the Program

```bash
source .venv/bin/activate
PYTHONPATH=Python-SDK python3 -u misty.py
```

The `-u` flag makes output appear immediately. When startup succeeds, the terminal prints `Window-display Misty is ready.` and then a status line every 5 seconds:

```
[status] body events: 40 | gaze yaw: -0.0 | present: True
```

- `body events` counts detections received from Misty.
- `present` is `True` while someone is in view.

Stop the program with `Ctrl+C`. If Misty is moving or speaking unexpectedly, press **Halt!** in her web interface.

Run only one program that controls Misty at a time. Do not run `AR.py`, `old.py`, or `test.py` alongside `misty.py`.

## AR Cards

Each card is an ArUco tag printed from the online generator at https://chev.me/arucogen/:

- **Dictionary:** 5x5 (Misty's dictionary number is `7` in the code)
- **Marker IDs:** `1`, `2`, and `3`
- **Size:** 100 mm, printed at actual size (not "fit to page")
- **Border:** keep the black border around each tag

Hold each card about an arm's length from the glass, so the tag and the upper body are both in frame. If you hold a card too close, Misty may lose sight of the person and treat them as gone.

## Settings

Settings are at the top of `misty.py`:

| Setting | Meaning |
|---------|---------|
| `ENGAGEMENT_DWELL_SECONDS` | How long someone must stay in view before the greeting |
| `GONE_AFTER_SECONDS` | How long without a detection before the visit ends |
| `WAIT_FOR_CARD_SECONDS` | How long Misty waits for a card before giving up |
| `CARD_REMINDER_SECONDS` | When Misty gives one reminder during the wait |
| `BODY_MIN_CONFIDENCE` | Minimum detection confidence (0 to 1) for a person |
| `GAZE_TRACKING` | `True` turns body-following head gaze on, `False` turns it off |
| `MIN_HEAD_DURATION` | Minimum time for a head move; raise it if the head looks snappy |

## Music

Songs play from files stored on Misty, not from your computer. To add a song:

1. Put the MP3 in the project folder.
2. Open `music.py` and set `FILE_ON_MAC` and `FILE_ON_MISTY` to the file name.
3. Run the upload once:

   ```bash
   PYTHONPATH=Python-SDK python3 music.py
   ```

4. Add the file name to `musicLib` in `do_sing()` in `misty.py`.

Every file in `musicLib` must already be on Misty, or that song will fail to play.

## Jokes

Jokes are stored in `jokeLib` inside `do_joke()`. Each joke is a two-part list: the setup, then the punchline.

## Troubleshooting

- **Nothing happens and the terminal goes quiet:** Misty isn't reachable. Run the `ping` test. The program waits silently when there's no connection.
- **Head moves too fast or jerks:** Raise `MIN_HEAD_DURATION`, or set `GAZE_TRACKING = False`.
- **Visitor resets while holding a card:** Step back so the upper body is in frame.
- **Output appears late:** Run with `python3 -u`.
- **`NotOpenSSLWarning` at startup:** This comes from the Python build and is harmless. It shouldn't appear with the Homebrew Python 3.13 setup above.

## Project Files

| File | Purpose |
|------|---------|
| `misty.py` | Main program: detection, interaction flow, activities |
| `music.py` | Uploads MP3 files to Misty |
| `AR.py`, `old.py`, `test.py` | Earlier experiments. Do not run them alongside `misty.py` |
| `Python-SDK/` | Misty Python SDK (git submodule) |
| `*.mp3` | Songs uploaded to Misty |

## Limitations

- Misty can't tell people apart. Each visit is based on someone being in view, not on who they are.
- Body detection doesn't measure distance, so the proximity thresholds in the code are not calibrated.
- Gaze direction is an approximation from the detected body position.
