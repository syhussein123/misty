# Run with PYTHONPATH=Python-SDK python3 misty.py
from mistyPy.GenerateRobot import RobotGenerator
from mistyPy.Robot import Robot

# Run once to update the command list. Comment this out after it succeeds.
#RobotGenerator("192.168.86.40")
RobotGenerator("192.168.0.149")
#misty = Robot("192.168.86.40")
misty = Robot("192.168.0.149")
import time
import random
import threading
from mistyPy.Robot import Robot
from mistyPy.Events import Events


GONE_AFTER_SECONDS = 5.0 # A face is treated as gone if Misty has not seen it recently.
FACE_DEBOUNCE_MS = 300 # Face event frequency.
ENGAGEMENT_DWELL_SECONDS = 2.5 # Require a person to remain visible before starting conversation. This prevents Misty from talking to every passerby.
WAIT_FOR_CARD_SECONDS = 10 # Waiting for AR card.
CARD_REMINDER_SECONDS = 5 # Give one polite reminder while waiting.
AR_DICTIONARY = 7
TAG_SIZE_MM = 100

TAG_FOR_ACTIVITY = {
    1: "dance",
    2: "sing",
    3: "joke",
}

TAG_LABEL = {
    1: "1",
    2: "2",
    3: "3", 
}
#proxemic variables
FAR_DISTANCE = 250 
INVITATION_DISTANCE = 180
CLOSE_DISTANCE = 70

#head and gaze variables
MAX_GAZE_YAW = 25
BRIEF_GLANCE_SECONDS = 0.7
MUTUAL_GAZE_SECONDS = 1.2
GAZE_AVERSION_SECONDS = 0.8
# conversation threads
conversation_lock = threading.Lock()
notice_lock = threading.Lock()
card_event = threading.Event()
accepting_cards = False
chosen = {"tag": None}
last_seen_time = 0
first_seen_time = 0
latest_face = {
    "bearing": 0,
    "elevation": 0,
    "distance": None,
}
engagement_thread_running = False
FACE_IMAGES = {
    "idle": "e_DefaultContent.jpg",
    "friendly": 'e_Admiration.jpg',
    "happy": "e_Joy.jpg",
    "thinking": "e_Contempt.jpg",
    "confused": "e_Terror.jpg",
    "goodbye": "e_Admiration.jpg",
    "listen": "e_Surprise.jpg"
}
BODY_MIN_CONFIDENCE = 0.6
RAD_TO_DEG = 57.2958

def show_face(name):
    filename = FACE_IMAGES.get(name)
    if not filename:
        return
    try:
        misty.display_image(filename)
    except Exception as exc:
        print(f"[face image skipped: {exc}]")

#speech functions for just saying with more human like pauses
def say(text, pause=None):
    # Speak and wait long enough to avoid overlapping lines.
    print("MISTY:", text) #terminal view so we know what is going on
    misty.set_default_volume(100)
    misty.speak(text, speechRate = 1.75)
    if pause is None:
        pause = max(1.4, len(text) / 13) #trying to figure out how long to wait in between sentences that are back to back 
    time.sleep(pause)

HEAD_LOCK = threading.Lock()
MIN_HEAD_DURATION = 1.2  # shorter moves look like snapping, increase this variable if you see snapping happen again 
def move_head(pitch=0, roll=0, yaw=0, duration=1.2):
    duration = max(duration, MIN_HEAD_DURATION)
    # Wait for the head to be free, then run the move to completion.
    # Commands run in order and none are dropped.
    with HEAD_LOCK:
        try:
            misty.move_head(pitch=pitch,roll=roll,yaw=yaw,duration=duration,units="degrees")
        except Exception as exc:
            print(f"[head motion skipped: {exc}]", flush=True)
        time.sleep(duration)

#head and gaze movements
def neutral_head():
    move_head(pitch=0,roll=0,yaw=0,duration=0.4)

def clamp(value, low, high):
    return max(low, min(high, value))

GAZE_TRACKING = True
GAZE_DEADBAND_DEG = 8            # ignore changes smaller than this
GAZE_MIN_INTERVAL_SECONDS = 2.0  # re-aim at most once every 2 seconds
GAZE_SMOOTHING = 0.2             # 0 to 1; lower is smoother

last_gaze = {"yaw": None, "time": 0}

def look_toward_latest_face():
    if not GAZE_TRACKING:
        return
    if time.time() - last_gaze["time"] < GAZE_MIN_INTERVAL_SECONDS:
        return

    bearing = latest_face.get("bearing") or 0
    yaw = clamp(bearing, -MAX_GAZE_YAW, MAX_GAZE_YAW)

    if last_gaze["yaw"] is not None and abs(yaw - last_gaze["yaw"]) < GAZE_DEADBAND_DEG:
        return

    last_gaze["yaw"] = yaw
    last_gaze["time"] = time.time()

    pitch = clamp(-(latest_face.get("elevation") or 0), -10, 10)
    move_head(pitch=pitch, roll=0, yaw=yaw, duration=1.2)


def brief_glance():
    look_toward_latest_face()
    time.sleep(BRIEF_GLANCE_SECONDS)
    # Slight gaze aversion
    direction = random.choice([-8, 8])
    move_head(pitch=2,yaw=direction,duration=0.35)

def mutual_gaze():
    look_toward_latest_face()
    time.sleep(MUTUAL_GAZE_SECONDS)

def gaze_aversion(style="side"):
    if style == "down":
        pitch = 8
        yaw = random.choice([-5, 5])

    elif style == "thinking":
        pitch = -4
        yaw = random.choice([-12, 12])

    else:
        pitch = 2
        yaw = -8
    move_head(pitch=pitch, roll=0, yaw=yaw, duration=0.45)

def return_gaze():
    look_toward_latest_face()

def soft_gaze():
    bearing = latest_face.get("bearing") or 0
    yaw = clamp(bearing, -8, 8)
    move_head(pitch=4, roll=0, yaw=yaw, duration=0.5)

def idle_glance():
    # Slow, small left-right glances used only when no one is in view.
    # Keep the yaw small so the neck stays comfortable.
    for yaw in (6, -6, 3, -3, 0):
        move_head(pitch=0, roll=0, yaw=yaw, duration=1.5)
        time.sleep(1.0)

def idle_loop():
    while True:
        time.sleep(8)
        # Glance around only when no visit is happening and no one is in view
        if not face_is_present() and not conversation_lock.locked():
            idle_glance()


# ============================================================
# GESTURES
# ============================================================

def wave():
    misty.start_action("wave") #trying to see if this can replace the original wave we have 
    # misty.move_arms(None, -45, duration=1.0)
    # time.sleep(0.8)
    # for _ in range(2):
    #     misty.move_arms(None, -20, duration=0.3)
    #     time.sleep(0.3)
    #     misty.move_arms(None, -45, duration=0.3)
    #     time.sleep(0.3)
    # misty.move_arms(None,90,duration=0.8)

#something smaller
def small_wave():
    misty.move_arms(None,-20,duration=0.5)
    time.sleep(0.4)
    misty.move_arms(None,5,duration=0.35)
    time.sleep(0.3)
    misty.move_arms(None,90,duration=0.6)

#rhythmic movements to align with speech 
def beat_gesture():
    misty.move_arms(None,30,duration=0.25)
    time.sleep(0.25)
    misty.move_arms(None,15,duration=0.25)

#something to look inviting when someone starts 
def open_invitation_gesture():
    misty.move_arms(35,35,duration=0.6)
    time.sleep(0.6)
    misty.move_arms(90,90,duration=0.6)


def thinking_pose():
    misty.start_action("thinking") # i want to see if this action line can replace the move head. 
    show_face("thinking")
    #move_head(pitch=-3,roll=5,yaw=12,duration=0.5)

def confused_pose():
    misty.start_action("confused")
    show_face("confused")
    #move_head(pitch=4,roll=7,yaw=-8,duration=0.5)

#facial presence functions
def face_is_present():
    return (time.time() - last_seen_time) < GONE_AFTER_SECONDS

def current_distance():
    return latest_face.get("distance")

def proxemic_zone():
    distance = current_distance()
    if distance is None:
        return "unknown"
    if distance > FAR_DISTANCE:
        return "far"
    if distance > INVITATION_DISTANCE:
        return "public"
    if distance > CLOSE_DISTANCE:
        return "social"
    return "very_close"

#detecting when soemone enters the zone
def notice_passed_person():
    if notice_lock.locked():
        return
    with notice_lock:
        if conversation_lock.locked():
            return
        zone = proxemic_zone()
        if zone == "far":
            # No engagement at all.
            return
        brief_glance()
        # Only a tiny wave in public/social space.
        if zone in ("public", "social"):
            small_wave()
        # Then stop.
        neutral_head()

def do_dance():
    show_face("happy")
    return_gaze()
    say("Number 1? Okay! Let's dance!")
    misty.display_image("e_EcstacyStarryEyed")
    misty.move_arms(-25, -25, duration=0.6)
    for _ in range(4):
        misty.move_arms(-90, -90, duration=0.8)
        move_head(pitch=0, roll=-5, yaw=-15, duration=0.3)
        misty.change_led(0, 0, 255)  # blue
        move_head(pitch=0, roll=5, yaw=15, duration=0.3)
        misty.change_led(0, 255, 0)  # green
        misty.move_arms(90, 90, duration=0.8)
        misty.change_led(255, 0, 0)  # red
    neutral_head()
    show_face("idle")
    misty.change_led(255, 255, 255) #always reset to white after for song and yamadas calm emotion 

def do_sing():
    show_face("happy")
    return_gaze()
    misty.start_action("surprise")
    musicLib = ["baby.mp3", "beautiful.mp3", "charli.mp3", "drake.mp3", "kanye.mp3", "pitbull.mp3"]
    song = random.choice(musicLib) 
    say("Number 2! Here's a little song for you.") 
    misty.change_led(255, 157, 0) #amber yellow for song and yamadas happiness
    misty.play_audio(fileName=song, volume=100)
    time.sleep(12)  # wait for the clip to finish
    misty.change_led(255, 255, 255) #always reset to white after for song and yamadas calm emotion 

def do_joke():
    jokeLib = [
        ["Why did the robot go on a diet?", "Because it had too many bytes!"],
        ["Why was the robot so bad at soccer?", "Because it kept kicking up sparks!"],
        ["Why did the robot cross the road?", "To get to the other side!"],
        ["Why did the robot get a bad grade?", "It kept making too many bugs in its work!"],
        ["What do you call a robot that always takes the long way?", "R2 detour!"],
        ["Why did the robot apply to art school?", "It had a lot of pixels to express!"],
        ["Why don't robots ever get lost?", "They always follow their path!"],
        ["What did the robot say after its first date?", "I'm feeling a little charged up!"],
    ]
    currentJoke = random.choice(jokeLib)
    show_face("happy")
    return_gaze()
    say("You chose ID number 3! I have a joke for you.")
    time.sleep(0.4)
    misty.change_led(255, 132, 0) #surpise color from song and yamada 2018 follow up student with seven distinct emotions instead
    mutual_gaze()
    say(currentJoke[0])
    thinking_pose()
    misty.start_action("surprise")
    return_gaze()
    say(currentJoke[1])
    say("Ha ha! I hope you liked that one.")
    misty.change_led(255, 255, 255) #always reset to white after for song and yamadas calm emotion 
    
ACTIVITIES = {
    "dance": do_dance,
    "sing": do_sing,
    "joke": do_joke,
}

#these functions handle card choices
def explain_choices():
    show_face("friendly")
    return_gaze()
    say("Choose one card.")
    beat_gesture()
    say( "1 is dance.") # originally red 
    beat_gesture()
    say("2 is a song.") #originally blue
    beat_gesture()
    say("3 is a joke.") #originally yellow
    say("Hold your card up to the glass to play!")
    misty.start_action("listen")
    gaze_aversion("side")


def wait_for_card():
    # 0 seconds - users turn, 2 seconds - gaze aversion, 5 seconds - gentle reminder about card selection, 10 seconds - politely end waiting 
    global accepting_cards
    card_event.clear()
    chosen["tag"] = None
    accepting_cards = True
    started = time.time()
    aversion_done = False
    reminder_done = False
    while True:
        if card_event.wait(timeout=0.2):
            accepting_cards = False
            return chosen["tag"]
        elapsed = time.time() - started
        if not face_is_present():
            accepting_cards = False
            return None
        # Gaze aversion while the user is choosing.
        if elapsed >= 2.0 and not aversion_done:
            gaze_aversion("side")
            aversion_done = True
        # One polite reminder only.
        if elapsed >= CARD_REMINDER_SECONDS and not reminder_done:
            return_gaze()
            say("Take your time. " "You can choose 1 of 3 different actions", pause=2.2)
            gaze_aversion("side")
            reminder_done = True
        if elapsed >= WAIT_FOR_CARD_SECONDS:
            accepting_cards = False
            say("I didn't see your card. " "Let's try again later!", "Bye for now!")
            return None
        
#AR card logic
def acknowledge_card(tag):
    global last_seen_time
    color = TAG_LABEL[tag]
    activity = TAG_FOR_ACTIVITY[tag]
    thinking_pose()
    time.sleep(0.7)
    return_gaze()
    show_face("happy")
    # say(f"You chose {color.capitalize()}! Good choice.", pause=1.3)
    try:
        ACTIVITIES[activity]()
    finally:
        # Misty turns during dance, so we want to ensure that the person is still acknowledged after
        last_seen_time = time.time()

def polite_goodbye():
    show_face("goodbye")
    if face_is_present():
        soft_gaze()
        say("Thanks for playing with me. " "Have a great day!")
        wave()
    # if user walks away mid gam
    else:
        print("[Visitor already left - silent reset]")
        say("Bye for `now! I hope you have a great day!")
    neutral_head()
    misty.move_arms(90,90,duration=0.8)
    show_face("idle")

def no_response_goodbye():
    show_face("friendly")
    return_gaze()
    say("No worries. Maybe next time!")
    small_wave()
    gaze_aversion("side")
    neutral_head()


def run_conversation():
    with conversation_lock:
        if not face_is_present(): #is the person present? 
            return
        zone = proxemic_zone()
        if zone in ("far", "public"):
            return
        if zone == "very_close":
            soft_gaze()
        else:
            mutual_gaze()
        show_face("friendly")
        say("Oh, hello there!", pause=1.0)
        wave()
        return_gaze()
        say("I'm Pip, your Brain Break Robot!" "Let's play a quick activity!")
        open_invitation_gesture()
        explain_choices()
        rounds = 0
        while face_is_present():
            tag = wait_for_card()
            if tag is None:
                if face_is_present():
                    no_response_goodbye()
                break
            rounds += 1
            acknowledge_card(tag)
            if not face_is_present():
                break
            return_gaze()
            say("Would you like to try another card?")
            gaze_aversion("side")
        polite_goodbye()

def engagement_monitor():
    global engagement_thread_running
    try:
        while True:
            if conversation_lock.locked():
                return
            if not face_is_present():
                return
            visible_for = (
                time.time() - first_seen_time
            )
            if visible_for >= ENGAGEMENT_DWELL_SECONDS:
                zone = proxemic_zone()
                if zone in ("social", "very_close", "unknown"):
                    run_conversation()
                return
            time.sleep(0.1)
    finally:
        engagement_thread_running = False

def tag_callback(data):
    if (not accepting_cards or card_event.is_set()):
        return
    message = data.get("message",{})
    tag_id = (message.get("tagId") if message.get("tagId") is not None else message.get("TagId"))
    if tag_id in TAG_FOR_ACTIVITY:
        chosen["tag"] = tag_id
        card_event.set()

def body_callback(data):
    global last_seen_time, first_seen_time, engagement_thread_running
    event_counts["body"] += 1
    message = data.get("message", {})
    if message.get("description") != "person":
        return
    if message.get("confidence", 0) < BODY_MIN_CONFIDENCE:
        return

    now = time.time()
    was_gone = (now - last_seen_time) > GONE_AFTER_SECONDS
    last_seen_time = now
    new_yaw = message.get("yaw", 0) * RAD_TO_DEG
    old_yaw = latest_face.get("bearing") or 0
    latest_face["bearing"] = old_yaw + GAZE_SMOOTHING * (new_yaw - old_yaw)
    latest_face["elevation"] = message.get("pitch", 0) * RAD_TO_DEG
    latest_face["distance"] = None
    if was_gone:
        first_seen_time = now
        threading.Thread(target=notice_passed_person, daemon=True).start()
    if not engagement_thread_running and not conversation_lock.locked():
        engagement_thread_running = True
        threading.Thread(target=engagement_monitor, daemon=True).start()

#main start
event_counts = {"face": 0, "body": 0}
def status_monitor():
    while True:
        time.sleep(5)
        print(
            f"[status] body events: {event_counts['body']} | "
            f"gaze yaw: {latest_face['bearing']:.1f} | "
            f"present: {face_is_present()}",
            flush=True,
        )
try:
    show_face("idle")
    neutral_head()
    misty.move_arms(90, 90, duration=0.8)
    misty.change_led(100, 70, 160)
    misty.register_event(Events.ArTagDetection,"tags_seen",callback_function=tag_callback,keep_alive=True)
    misty.register_event(Events.ObjectDetection,"body_seen",callback_function=body_callback,keep_alive=True)
    misty.start_ar_tag_detector(dictionary=AR_DICTIONARY,tagSizeMm=TAG_SIZE_MM)
    misty.start_object_detector(minimumConfidence=0.5)
    threading.Thread(target=status_monitor, daemon=True).start()
    threading.Thread(target=idle_loop, daemon=True).start()
    misty.display_image("e_Love.jpg")
    print("Window-display Misty is ready.", flush=True)
    misty.keep_alive()
finally:
    try:
        misty.stop_ar_tag_detector()
    except Exception:
        pass
    try:
        misty.stop_object_detector()
    except Exception:
        pass
    try:
        neutral_head()
        misty.move_arms(90, 90, duration=0.8)
    except Exception:
        pass
    misty.unregister_all_events()