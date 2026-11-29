import time
import random
import threading
from mistyPy.Robot import Robot
from mistyPy.Events import Events

misty = Robot("192.168.86.40")

# ---------- Settings ----------
DWELL_SECONDS = 3.0             # how long someone must stand in view before the game starts
GONE_SECONDS = 3.0              # no sighting for this long means the person has left
BODY_MIN_CONFIDENCE = 0.6
RAD_TO_DEG = 57.2958
WAIT_FOR_CARD_SECONDS = 10      # how long to wait for a card before giving up
CARD_REMINDER_SECONDS = 5       # one reminder after this long
AR_DICTIONARY = 7
TAG_SIZE_MM = 100
SONG_SECONDS = 12               # length of the song clips; adjust per clip if needed
SONGS = ["baby.mp3", "beautiful.mp3"]

ACTIVITY_FOR_TAG = {1: "dance", 2: "sing", 3: "joke"}

JOKES = [
    ("Why did the robot go on a diet?", "Because it had too many bytes!"),
    ("Why was the robot so bad at soccer?", "Because it kept kicking up sparks!"),
    ("Why did the robot cross the road?", "To get to the other side!"),
]

# ---------- Shared state ----------
state_lock = threading.Lock()
last_seen = 0.0
first_seen = 0.0
card_event = threading.Event()
accepting_cards = False
chosen = {"tag": None}


# ---------- Callbacks (run in Misty's event threads) ----------
def body_callback(data):
    global last_seen, first_seen
    msg = data.get("message", {})
    if msg.get("description") != "person":
        return
    if msg.get("confidence", 0) < BODY_MIN_CONFIDENCE:
        return
    now = time.time()
    with state_lock:
        if now - last_seen > GONE_SECONDS:
            first_seen = now          # a new arrival
        last_seen = now


def tag_callback(data):
    if not accepting_cards or card_event.is_set():
        return
    tag_id = data.get("message", {}).get("tagId")
    if tag_id in ACTIVITY_FOR_TAG:
        chosen["tag"] = tag_id
        card_event.set()


# ---------- Helpers ----------
def present():
    return time.time() - last_seen < GONE_SECONDS


def say(text, pause=None):
    print("MISTY:", text, flush=True)
    misty.speak(text)
    time.sleep(pause if pause is not None else max(1.5, len(text) / 13))


def play(action, pause=2.0):
    # Preset actions from the Misty action list (names must match exactly)
    print("ACTION:", action, flush=True)
    try:
        misty.start_action(action)
    except Exception as exc:
        print(f"[action skipped: {exc}]", flush=True)
    time.sleep(pause)


# ---------- States ----------
def greet():
    say("Oh, hello there! Would you like to play a game?")
    play("wave", pause=3.0)


def ask_for_card():
    """Waiting state: returns a tag ID, or None if the visitor leaves or stays silent."""
    global accepting_cards
    card_event.clear()
    chosen["tag"] = None
    say("Hold a card up to the glass. 1 is dance, 2 is a song, 3 is a joke.")
    accepting_cards = True
    started = time.time()
    reminded = False
    try:
        while present() and time.time() - started < WAIT_FOR_CARD_SECONDS:
            if card_event.wait(timeout=0.2):
                return chosen["tag"]
            if not reminded and time.time() - started > CARD_REMINDER_SECONDS:
                say("Take your time.")
                reminded = True
        return None
    finally:
        accepting_cards = False


def do_dance():
    say("Let's dance!")
    play("party", pause=6.0)


def do_sing():
    say("Here's a little song for you.")
    misty.change_led(0, 0, 255)
    misty.play_audio(fileName=random.choice(SONGS), volume=100)
    time.sleep(SONG_SECONDS)
    misty.change_led(100, 70, 160)


def do_joke():
    setup, punchline = random.choice(JOKES)
    say(setup)
    time.sleep(1.0)
    say(punchline)


ACTIVITIES = {"dance": do_dance, "sing": do_sing, "joke": do_joke}


def goodbye():
    if present():
        say("Thanks for playing with me. Have a great day!")
        play("wave", pause=3.0)
    else:
        print("[visitor left, silent reset]", flush=True)
    play("body-reset", pause=1.0)


# ---------- Visit ----------
def visit():
    greet()
    while present():
        tag = ask_for_card()
        if tag is None:
            break
        ACTIVITIES[ACTIVITY_FOR_TAG[tag]]()
        if not present():
            break
        say("Want to try another card?")
    goodbye()


def run():
    """Main loop: start a visit when someone has stayed in view long enough."""
    while True:
        if present() and time.time() - first_seen >= DWELL_SECONDS:
            visit()
            print("[visit ended]", flush=True)
            # Don't start another visit until the current person has left
            while present():
                time.sleep(0.5)
        time.sleep(0.2)


# ---------- Startup ----------
try:
    misty.change_led(100, 70, 160)
    misty.move_head(pitch=0, roll=0, yaw=0, duration=1.0, units="degrees")

    misty.register_event(Events.ObjectDetection, "body_seen",
                         callback_function=body_callback, keep_alive=True)
    misty.register_event(Events.ArTagDetection, "tags_seen",
                         callback_function=tag_callback, keep_alive=True)

    misty.start_object_detector(minimumConfidence=0.5)
    misty.start_ar_tag_detector(dictionary=AR_DICTIONARY, tagSizeMm=TAG_SIZE_MM)

    print("Ready. Waiting for someone to stand in view.", flush=True)
    run()
finally:
    for stop in (misty.stop_object_detector, misty.stop_ar_tag_detector):
        try:
            stop()
        except Exception:
            pass
    misty.unregister_all_events()