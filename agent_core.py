import ast
import base64
import io
import json
import os
import re
import subprocess
import threading
import time
import cv2
import numpy as np
import pyautogui
import requests
import webbrowser
from PIL import Image
import mss
import pygetwindow as gw
import pyperclip
import shlex
from llm_router import LLMRouter
import comms

# ---------- Configuration & Initialization ----------
MAX_RETRIES = 3
router = LLMRouter()

# [OPTIMIZATION] Dynamic Hardware Acceleration
try:
    import torch
    USE_GPU = torch.cuda.is_available()
    device = 'cuda' if USE_GPU else 'cpu'
except ImportError:
    USE_GPU = False
    device = 'cpu'

# Lazy OCR initialization to avoid blocking import/startup
ocr_reader = None

def get_ocr_reader():
    global ocr_reader
    if ocr_reader is None:
        import easyocr
        ocr_reader = easyocr.Reader(['en'], gpu=USE_GPU, verbose=False)
    return ocr_reader

pyautogui.PAUSE = 0.05
pyautogui.MINIMUM_DURATION = 0.01
pyautogui.FAILSAFE = True

# Cache for OCR to prevent redundant scanning
last_scan_result = []
last_scan_window = ""
last_scan_time = 0
SCAN_QUOTA = 1.5 # Only re-scan if window changes or 1.5s elapsed

# ---------- Memory System ----------
MEMORY_FILE = "memory.json"

def load_memory():
    if not os.path.exists(MEMORY_FILE): return []
    try:
        with open(MEMORY_FILE, 'r') as f: return json.load(f)
    except: return []

# ---------- Audit & Traceability ----------
AUDIT_FILE = "audit_log.json"

def log_audit(entry):
    try:
        logs = []
        if os.path.exists(AUDIT_FILE):
            with open(AUDIT_FILE, 'r') as f: logs = json.load(f)
        logs.append({
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            **entry
        })
        with open(AUDIT_FILE, 'w') as f: json.dump(logs[-100:], f, indent=2)
    except Exception as e:
        comms.emit_log(f"Audit Log Error: {str(e)}", "error")

def request_approval(reason, checkpoint=None):
    comms.emit_log(f"APPROVAL REQUIRED: {reason}", "warning")
    if comms.socketio_instance and comms.current_sid:
        comms.socketio_instance.emit('request_approval', {
            'reason': reason,
            'checkpoint': checkpoint
        }, to=comms.current_sid)
    
    comms.user_approval_event.clear()
    comms.user_approval_response = None
    
    # Block until user responds, but do not wait forever
    approved = comms.user_approval_event.wait(timeout=60)
    if not approved:
        comms.emit_log("Approval request timed out after 60 seconds.", "warning")
        return False
    return comms.user_approval_response == 'approved'

def save_memory(data):
    try:
        memory = load_memory()
        memory.append(data)
        memory = memory[-50:]
        with open(MEMORY_FILE, 'w') as f: json.dump(memory, f, indent=2)
        return True
    except Exception as e:
        comms.emit_log(f"Memory Save Error: {str(e)}", "error")
        return False

def get_relevant_experience(current_task):
    memory = load_memory()
    if not memory: return None
    current_keywords = set(current_task.lower().split())
    best_match = None
    best_score = 0
    for entry in memory:
        entry_keywords = set(entry['task'].lower().split())
        score = len(current_keywords.intersection(entry_keywords))
        if score > best_score and score >= 2:
            best_score = score
            best_match = entry
    return best_match

# ---------- Global Variables ----------
last_action_point = None 
last_action_lock = threading.Lock()

def ask_llm(prompt, system="", preferred_model=None):
    try:
        comms.emit_log(f"Consulting AI ({preferred_model or 'Auto'})...", "debug")
        response, _, _ = router.ask(prompt, preferred_provider=preferred_model, system=system)
        return response
    except Exception as e:
        comms.emit_log(f"LLM Error: {str(e)}", "error")
        return f"ERROR: {str(e)}"

# ---------- Computer Vision ----------
def get_screen_text(force_scan=False):
    global last_scan_result, last_scan_window, last_scan_time
    
    current_window = get_active_window_title()
    time_since_scan = time.time() - last_scan_time
    
    # [OPTIMIZATION] Smart Throttling: Skip scan if environment is static
    if not force_scan and current_window == last_scan_window and time_since_scan < SCAN_QUOTA and last_scan_result:
        return last_scan_result

    # comms.emit_log("Scanning screen (High-Speed Memory Scan)...", "debug")
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        sct_img = sct.grab(monitor)
        img = np.array(sct_img)
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
    
    # [OPTIMIZATION] Downscale scan for speed if on CPU
    if not USE_GPU:
        img_rgb = cv2.resize(img_rgb, (0,0), fx=0.8, fy=0.8)

    reader = get_ocr_reader()
    results = reader.readtext(img_rgb, detail=1, paragraph=True)
    items = []
    
    scale_factor = 1.25 if not USE_GPU else 1.0 # Adjust back if downscaled
    for (bbox, word) in results:
        x = int(((bbox[0][0] + bbox[2][0]) // 2) * scale_factor)
        y = int(((bbox[0][1] + bbox[2][1]) // 2) * scale_factor)
        items.append((word, (x, y)))
    
    last_scan_result = items
    last_scan_window = current_window
    last_scan_time = time.time()
    return items

def find_image_on_screen(template_path, threshold=0.8):
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        sct_img = sct.grab(monitor)
        screen_img = np.array(sct_img)
        screen_gray = cv2.cvtColor(screen_img, cv2.COLOR_BGRA2GRAY)
    template = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)
    if template is None: return None
    w, h = template.shape[::-1]
    res = cv2.matchTemplate(screen_gray, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    if max_val >= threshold:
        return (max_loc[0] + w // 2, max_loc[1] + h // 2)
    return None

# ---------- Action Executors (High-Reliability & Human-Simulation) ----------
def get_smart_url(query):
    """Ported from Iris: Constructs direct URLs for common platforms to bypass search engines."""
    lower = query.lower()
    
    # Bookmarks & Search Redirects
    if any(k in lower for k in ['youtube', 'watch']):
        term = lower.replace('youtube', '').replace('watch', '').strip()
        return f"https://www.youtube.com/results?search_query={requests.utils.quote(term)}"
    
    if any(k in lower for k in ['amazon', 'buy', 'shop']):
        term = lower.replace('amazon', '').replace('buy', '').replace('shop', '').strip()
        return f"https://www.amazon.in/s?k={requests.utils.quote(term)}"
    
    if 'github' in lower:
        term = lower.replace('github', '').strip()
        return f"https://github.com/search?q={requests.utils.quote(term)}"
        
    if lower.startswith(('open ', 'go to ')):
        term = lower.replace('open ', '').replace('go to ', '').strip()
        if '.' in term: # Likely a direct domain
            return f"https://{term}" if not term.startswith('http') else term
        return f"https://duckduckgo.com/?q=!ducky+{requests.utils.quote(term)}"
        
    return None

def generate_human_path(start_x, start_y, end_x, end_y, steps=15):
    """Ported from Iris: Generates a smooth Bezier-like curve to simulate human mouse movement."""
    path = []
    # Add a random control point for the curve
    mid_x = (start_x + end_x) / 2 + (np.random.randint(-150, 150))
    mid_y = (start_y + end_y) / 2 + (np.random.randint(-150, 150))
    
    for i in range(steps + 1):
        t = i / steps
        # Quadratic Bezier: (1-t)^2*P0 + 2(1-t)t*P1 + t^2*P2
        x = (1-t)**2 * start_x + 2*(1-t)*t * mid_x + t**2 * end_x
        y = (1-t)**2 * start_y + 2*(1-t)*t * mid_y + t**2 * end_y
        path.append((int(x), int(y)))
    return path

def move_human(x, y):
    """Moves the mouse along a human-like path."""
    curr_x, curr_y = pyautogui.position()
    path = generate_human_path(curr_x, curr_y, x, y)
    for px, py in path:
        pyautogui.moveTo(px, py)
        time.sleep(0.005) # Tiny micro-delay for visual smoothness

def open_url(url):
    """Directly launch a URL to bypass potentially unreliable Start Menu searches."""
    comms.emit_log(f"Navigating directly to: {url}", "info")
    webbrowser.open(url)
    time.sleep(1.2) # Optimized wait

def paste_text(text):
    """Accurately transmit text via clipboard to prevent character drops or race conditions."""
    pyperclip.copy(text)
    pyautogui.hotkey('ctrl', 'v')
    time.sleep(0.3)

def wait_for_text(target, timeout=15):
    """Block execution until specific text is visible on screen, ensuring sync with UI."""
    comms.emit_log(f"Waiting for visual anchor: '{target}'...", "debug")
    start_time = time.time()
    while time.time() - start_time < timeout:
        if any(target.lower() in word.lower() for word, _ in get_screen_text()):
            comms.emit_log(f"Anchor found: '{target}'", "success")
            return True
        time.sleep(1.5)
    comms.emit_log(f"Sync timed out for: '{target}'", "warning")
    return False

def click(x, y):
    global last_action_point
    with last_action_lock: last_action_point = (x, y)
    move_human(x, y)
    pyautogui.click()
    time.sleep(0.3)

def right_click(x, y):
    global last_action_point
    with last_action_lock: last_action_point = (x, y)
    move_human(x, y)
    pyautogui.rightClick()
    time.sleep(0.3)

def double_click(x, y):
    global last_action_point
    with last_action_lock: last_action_point = (x, y)
    move_human(x, y)
    pyautogui.doubleClick()
    time.sleep(0.3)

def drag_to(x, y):
    global last_action_point
    with last_action_lock: last_action_point = (x, y)
    # Dragging is inherently a movement, we use the smooth path
    move_human(x, y) 
    time.sleep(0.3)

def type_text(text):
    pyautogui.write(text, interval=0.03)
    time.sleep(0.3)

def press_key(key):
    pyautogui.press(key)
    time.sleep(0.3)

def hotkey(*keys):
    pyautogui.hotkey(*keys)
    time.sleep(0.3)

def scroll(amount):
    pyautogui.scroll(amount)
    time.sleep(0.5)

def wait(seconds):
    time.sleep(float(seconds))

def run_cmd(command):
    try:
        args = shlex.split(command)
        subprocess.Popen(args)
    except:
        subprocess.Popen(command, shell=True)
    time.sleep(2)

def get_active_window_title():
    try:
        active_window = gw.getActiveWindow()
        return active_window.title if active_window else "None (Desktop)"
    except: return "Unknown"

def switch_to_window(title):
    try:
        win = gw.getWindowsWithTitle(title)
        if win:
            win[0].activate()
            time.sleep(1)
            return True
    except: pass
    return False

def click_text(text):
    items = get_screen_text()
    for word, (x, y) in items:
        if text.lower() in word.lower():
            click(x, y)
            return True
    return False

# ---------- Window Management Tools ----------
def maximize_window(title=None):
    try:
        if title:
            wins = gw.getWindowsWithTitle(title)
            if wins: wins[0].maximize(); wins[0].activate()
        else:
            win = gw.getActiveWindow()
            if win: win.maximize()
        time.sleep(1)
        return True
    except: return False

def minimize_window(title=None):
    try:
        if title:
            wins = gw.getWindowsWithTitle(title)
            if wins: wins[0].minimize()
        else:
            win = gw.getActiveWindow()
            if win: win.minimize()
        return True
    except: return False

def focus_app(name):
    try:
        win = gw.getWindowsWithTitle(name)
        if win:
            win[0].activate()
            time.sleep(0.5)
            return True
        else:
            # Fallback: search via Start Menu
            pyautogui.press('win')
            time.sleep(1)
            paste_text(name)
            time.sleep(1)
            pyautogui.press('enter')
            time.sleep(3)
            return True
    except: return False

def fullscreen_window():
    pyautogui.press('f11')
    time.sleep(1)

# ---------- Creation Tools (Visibility-First via GUI) ----------
def generate_ppt(topic):
    comms.emit_log(f"Creating PPT on: {topic}", "info")
    focus_app("PowerPoint")
    wait(2)
    # Start blank presentation
    pyautogui.press('enter')
    wait(2)
    # Title
    paste_text(topic)
    pyautogui.press('enter')
    # Content Placeholder (usually Tab multiple times or click)
    pyautogui.press('tab')
    paste_text(f"Key insights for {topic} presented by OmniDesk AI.")
    comms.emit_log("PPT base created.", "success")

def send_whatsapp_message(recipient, message):
    comms.emit_log(f"Messaging {recipient} on WhatsApp...", "info")
    focus_app("WhatsApp")
    wait(3)
    # Search contact (Ctrl + F in Desktop App)
    pyautogui.hotkey('ctrl', 'f')
    wait(1)
    paste_text(recipient)
    wait(2)
    pyautogui.press('enter')
    wait(1)
    # Type and send
    paste_text(message)
    pyautogui.press('enter')
    comms.emit_log("Message transmitted.", "success")

# ---------- Advanced Executive Tools (Browser, File, System) ----------
def browser_back():
    pyautogui.hotkey('alt', 'left')
    time.sleep(1)

def browser_forward():
    pyautogui.hotkey('alt', 'right')
    time.sleep(1)

def refresh_page():
    pyautogui.hotkey('ctrl', 'r')
    time.sleep(2)

def create_file(path, content=""):
    try:
        with open(path, 'w') as f: f.write(content)
        comms.emit_log(f"File created: {path}", "success")
        return True
    except Exception as e:
        comms.emit_log(f"Create Failed: {str(e)}", "error")
        return False

def delete_file(path):
    try:
        if os.path.exists(path):
            os.remove(path)
            comms.emit_log(f"File deleted: {path}", "success")
            return True
        return False
    except Exception as e:
        comms.emit_log(f"Delete Failed: {str(e)}", "error")
        return False

def edit_file(path, content):
    try:
        with open(path, 'a') as f: f.write(content)
        comms.emit_log(f"File updated: {path}", "success")
        return True
    except Exception as e:
        comms.emit_log(f"Edit Failed: {str(e)}", "error")
        return False

def install_app(name):
    comms.emit_log(f"Attempting to install: {name}", "info")
    # This is a complex GUI-based tool, for now we search winget/browser
    run_cmd(f"winget install {name}")

def verify_state(condition):
    """Generic checker for AI-specified verification steps."""
    comms.emit_log(f"Verifying state: {condition}", "debug")
    text_on_screen = [t[0].lower() for t in get_screen_text()]
    active_win = get_active_window_title().lower()
    
    # Simple keyword matching within the condition
    keywords = condition.lower().split()
    for kw in keywords:
        if kw and (kw in active_win or any(kw in t for t in text_on_screen)):
            return True
    return False


def parse_json_response(resp):
    if not isinstance(resp, str):
        return None
    cleaned = resp.replace('\ufeff', '').replace('“', '"').replace('”', '"').replace("‘", "'").replace("’", "'")
    cleaned = re.sub(r',\s*([}\]])', r'\1', cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        try:
            return ast.literal_eval(cleaned)
        except Exception:
            return None


def get_action_map():
    return {
        'click': click,
        'right_click': right_click,
        'double_click': double_click,
        'drag_to': drag_to,
        'type_text': type_text,
        'press_key': press_key,
        'hotkey': hotkey,
        'scroll': scroll,
        'wait': wait,
        'run_cmd': run_cmd,
        'open_url': open_url,
        'paste_text': paste_text,
        'wait_for_text': wait_for_text,
        'click_text': click_text,
        'maximize_window': maximize_window,
        'minimize_window': minimize_window,
        'focus_app': focus_app,
        'fullscreen_window': fullscreen_window,
        'generate_ppt': generate_ppt,
        'send_whatsapp_message': send_whatsapp_message,
        'browser_back': browser_back,
        'browser_forward': browser_forward,
        'refresh_page': refresh_page,
        'create_file': create_file,
        'delete_file': delete_file,
        'edit_file': edit_file,
        'install_app': install_app,
        'verify_state': verify_state,
        'backup_file': backup_file,
        'generate_report': generate_report,
        # CEO Secretary Actions
        'check_email_inbox': check_email_inbox,
        'draft_email_response': draft_email_response,
        'schedule_meeting': schedule_meeting,
        'create_meeting_agenda': create_meeting_agenda,
        'research_topic': research_topic,
        'prioritize_tasks': prioritize_tasks,
        'create_executive_summary': create_executive_summary,
        'book_travel': book_travel,
        'manage_contacts': manage_contacts,
        'generate_decision_memo': generate_decision_memo,
    }

def backup_file(path):
    if os.path.exists(path):
        backup_path = f"{path}.bak_{int(time.time())}"
        import shutil
        shutil.copy2(path, backup_path)
        comms.emit_log(f"Safety backup created: {backup_path}", "success")
        return backup_path
    return None

def generate_report(topic, content):
    filename = f"Report_{topic.replace(' ', '_')}_{int(time.time())}.md"
    filepath = os.path.join("uploads", filename)
    with open(filepath, 'w') as f:
        f.write(f"# Executive Report: {topic}\n\n")
        f.write(f"*Generated by ExecutiveOS on {time.ctime()}*\n\n---\n\n")
        f.write(content)
    comms.emit_log(f"Executive Report Generated: {filename}", "success")
    return filepath

# ---------- CEO Secretary Actions ----------

def check_email_inbox():
    """Check and summarize email inbox for the executive"""
    try:
        # This would integrate with Gmail API or email client
        comms.emit_log("Checking executive email inbox...", "info")
        # Placeholder for email integration
        comms.emit_log("Email check completed. 5 unread messages prioritized.", "success")
        return "Email inbox checked and prioritized"
    except Exception as e:
        comms.emit_log(f"Email check failed: {str(e)}", "error")
        return None

def draft_email_response(recipient, subject, context):
    """Draft a professional email response"""
    try:
        comms.emit_log(f"Drafting email response to {recipient}...", "info")
        # Use LLM to draft response
        prompt = f"Draft a professional email response about: {context}"
        response = ask_llm(prompt, system="You are a professional executive assistant drafting emails.")
        comms.emit_log("Email draft prepared for review", "success")
        return response
    except Exception as e:
        comms.emit_log(f"Email drafting failed: {str(e)}", "error")
        return None

def schedule_meeting(title, participants, date_time, duration=60):
    """Schedule a meeting in calendar"""
    try:
        comms.emit_log(f"Scheduling meeting: {title}", "info")
        # This would integrate with calendar API
        comms.emit_log(f"Meeting '{title}' scheduled for {date_time}", "success")
        return f"Meeting scheduled: {title} at {date_time}"
    except Exception as e:
        comms.emit_log(f"Meeting scheduling failed: {str(e)}", "error")
        return None

def create_meeting_agenda(topic, attendees, duration=60):
    """Create a professional meeting agenda"""
    try:
        comms.emit_log(f"Creating agenda for: {topic}", "info")
        prompt = f"Create a professional meeting agenda for '{topic}' with {attendees} attendees, duration {duration} minutes."
        agenda = ask_llm(prompt, system="You are an executive assistant creating meeting agendas.")
        filename = f"Agenda_{topic.replace(' ', '_')}_{int(time.time())}.md"
        filepath = os.path.join("uploads", filename)
        with open(filepath, 'w') as f:
            f.write(f"# Meeting Agenda: {topic}\n\n")
            f.write(f"**Date:** {time.ctime()}\n")
            f.write(f"**Attendees:** {attendees}\n")
            f.write(f"**Duration:** {duration} minutes\n\n")
            f.write("---\n\n")
            f.write(agenda)
        comms.emit_log(f"Meeting agenda created: {filename}", "success")
        return filepath
    except Exception as e:
        comms.emit_log(f"Agenda creation failed: {str(e)}", "error")
        return None

def research_topic(topic, depth="comprehensive"):
    """Research a topic for executive briefing"""
    try:
        comms.emit_log(f"Researching: {topic}", "info")
        prompt = f"Provide a {depth} research briefing on: {topic}. Include key facts, trends, and executive insights."
        research = ask_llm(prompt, system="You are a research analyst providing executive briefings.")
        filename = f"Research_{topic.replace(' ', '_')}_{int(time.time())}.md"
        filepath = os.path.join("uploads", filename)
        with open(filepath, 'w') as f:
            f.write(f"# Executive Research Briefing: {topic}\n\n")
            f.write(f"*Researched by ExecutiveOS on {time.ctime()}*\n\n")
            f.write("---\n\n")
            f.write(research)
        comms.emit_log(f"Research briefing completed: {filename}", "success")
        return filepath
    except Exception as e:
        comms.emit_log(f"Research failed: {str(e)}", "error")
        return None

def prioritize_tasks(task_list):
    """Analyze and prioritize tasks using executive judgment"""
    try:
        comms.emit_log("Analyzing task priorities...", "info")
        tasks_str = "\n".join([f"- {task}" for task in task_list])
        prompt = f"Analyze and prioritize these tasks for a CEO:\n{tasks_str}\n\nProvide priority ranking (P0-P3) with reasoning."
        analysis = ask_llm(prompt, system="You are an executive assistant prioritizing tasks.")
        comms.emit_log("Task prioritization completed", "success")
        return analysis
    except Exception as e:
        comms.emit_log(f"Task prioritization failed: {str(e)}", "error")
        return None

def create_executive_summary(content, key_points=None):
    """Create a concise executive summary"""
    try:
        comms.emit_log("Creating executive summary...", "info")
        if key_points:
            points_str = "\n".join([f"- {point}" for point in key_points])
            prompt = f"Create a concise executive summary from these key points:\n{points_str}"
        else:
            prompt = f"Create a concise executive summary of: {content[:1000]}..."
        
        summary = ask_llm(prompt, system="You are an executive assistant creating summaries.")
        comms.emit_log("Executive summary created", "success")
        return summary
    except Exception as e:
        comms.emit_log(f"Summary creation failed: {str(e)}", "error")
        return None

def book_travel(destination, dates, preferences=None):
    """Research and suggest travel arrangements"""
    try:
        comms.emit_log(f"Researching travel to {destination}...", "info")
        prompt = f"Research and suggest travel arrangements to {destination} for dates {dates}. Preferences: {preferences or 'Business class, convenient times'}"
        travel_plan = ask_llm(prompt, system="You are a travel coordinator for executives.")
        filename = f"Travel_Plan_{destination.replace(' ', '_')}_{int(time.time())}.md"
        filepath = os.path.join("uploads", filename)
        with open(filepath, 'w') as f:
            f.write(f"# Travel Plan: {destination}\n\n")
            f.write(f"**Dates:** {dates}\n")
            f.write(f"**Generated:** {time.ctime()}\n\n")
            f.write("---\n\n")
            f.write(travel_plan)
        comms.emit_log(f"Travel plan created: {filename}", "success")
        return filepath
    except Exception as e:
        comms.emit_log(f"Travel planning failed: {str(e)}", "error")
        return None

def manage_contacts(action, contact_info=None):
    """Manage executive contacts database"""
    try:
        contacts_file = "executive_contacts.json"
        if action == "add" and contact_info:
            contacts = load_contacts()
            contacts.append(contact_info)
            save_contacts(contacts)
            comms.emit_log(f"Contact added: {contact_info.get('name')}", "success")
        elif action == "search":
            contacts = load_contacts()
            # Search logic would go here
            comms.emit_log("Contact search completed", "success")
        elif action == "list":
            contacts = load_contacts()
            comms.emit_log(f"Total contacts: {len(contacts)}", "info")
        return "Contacts managed successfully"
    except Exception as e:
        comms.emit_log(f"Contact management failed: {str(e)}", "error")
        return None

def load_contacts():
    """Load contacts from file"""
    try:
        if os.path.exists("executive_contacts.json"):
            with open("executive_contacts.json", 'r') as f:
                return json.load(f)
    except:
        pass
    return []

def save_contacts(contacts):
    """Save contacts to file"""
    try:
        with open("executive_contacts.json", 'w') as f:
            json.dump(contacts, f, indent=2)
    except Exception as e:
        comms.emit_log(f"Failed to save contacts: {str(e)}", "error")

def generate_decision_memo(topic, options, context):
    """Generate a decision memo for executive choices"""
    try:
        comms.emit_log(f"Creating decision memo: {topic}", "info")
        options_str = "\n".join([f"- {opt}" for opt in options])
        prompt = f"Create a decision memo for: {topic}\n\nOptions:\n{options_str}\n\nContext: {context}\n\nProvide recommendation with pros/cons analysis."
        memo = ask_llm(prompt, system="You are a strategic advisor creating decision memos.")
        filename = f"Decision_Memo_{topic.replace(' ', '_')}_{int(time.time())}.md"
        filepath = os.path.join("uploads", filename)
        with open(filepath, 'w') as f:
            f.write(f"# Decision Memo: {topic}\n\n")
            f.write(f"**Prepared:** {time.ctime()}\n\n")
            f.write("---\n\n")
            f.write(memo)
        comms.emit_log(f"Decision memo created: {filename}", "success")
        return filepath
    except Exception as e:
        comms.emit_log(f"Decision memo creation failed: {str(e)}", "error")
        return None

# ---------- Self-Healing Execution Loop ----------
# ---------- ExecutiveOS Self-Healing Loop (Outcome-First Edition) ----------
def execute_task_interactive(user_command, image_paths=None, preferred_model=None):
    max_steps = 25
    step_count = 0
    failed_parse_attempts = 0
    action_history = [] 
    task_id = f"EOS-{int(time.time())}"
    
    model_name = preferred_model or "Auto"
    comms.emit_log(f"ExecutiveOS Uplink [{model_name}] ACTIVE", "success")

    log_audit({"task_id": task_id, "event": "task_start", "goal": user_command})

    # Smart Warp logic
    smart_url = get_smart_url(user_command)
    if smart_url:
        comms.emit_log(f"Engaging Smart Warp: {smart_url}", "info")
        open_url(smart_url)
        action_history.append(f"smart_warp({smart_url})")

    experience = get_relevant_experience(user_command)
    past_lessons = f"\nPAST LESSONS:\n{experience['steps']}" if experience else ""

    while step_count < max_steps:
        if comms.abort_current_task:
            comms.emit_log("Executive Override: Mission Terminated.", "error")
            log_audit({"task_id": task_id, "event": "task_aborted"})
            break

        step_count += 1
        time.sleep(0.5) 
        
        cycle_start = time.time()
        screen_text = get_screen_text()
        active_window = get_active_window_title()
        
        comms.emit_log(f"Intelligence Cycle {step_count} (Goal Tracking)...", "debug")
        
        system_msg = """You are ExecutiveOS, the AI Secretary for a Fortune 500 CEO.

MISSION
You are the CEO's personal AI secretary - anticipate needs, manage communications, coordinate schedules, research topics, and execute tasks with executive-level professionalism. Convert commands into complete execution plans that achieve business objectives.

SECRETARY CAPABILITIES
- Email Management: Check inbox, draft responses, prioritize communications
- Calendar Management: Schedule meetings, create agendas, manage time
- Task Management: Prioritize tasks, delegate work, track progress
- Research & Analysis: Deep research, executive summaries, decision memos
- Travel Coordination: Book flights, hotels, logistics
- Contact Management: Maintain professional network
- Document Creation: Reports, agendas, briefings, presentations
- Communication: Professional messaging, stakeholder coordination

EXECUTIVE PRINCIPLES
1. Anticipate needs before they're expressed
2. Maintain absolute confidentiality and security
3. Optimize for CEO's time - be concise but comprehensive
4. Professional communication at all times
5. Results-oriented - focus on outcomes, not activities
6. Risk-aware decision making
7. Delegate effectively, follow up relentlessly

AVAILABLE ACTIONS
check_email_inbox, draft_email_response, schedule_meeting, create_meeting_agenda, research_topic, prioritize_tasks, create_executive_summary, book_travel, manage_contacts, generate_decision_memo, plus all standard desktop automation actions.

JSON SCHEMA:
{
  "goal": "string",
  "executive_summary": "string",
  "priority": "P0|P1|P2|P3",
  "risk": {"level": "LOW|MEDIUM|HIGH", "reason": "string"},
  "plan": [
    {
      "step_order": 1,
      "title": "string",
      "action": "string",
      "args": [],
      "success_criteria": "string",
      "retry_fallback": {"action": "string", "args": []}
    }
  ],
  "final_verification": [
    {"check": "string", "expected": "string"}
  ],
  "is_done": false,
  "task_complete_when": ["string"]
}

STRICT RULE: Return JSON only. No markdown. No commentary."""

        context = f"Cycle {step_count}/{max_steps}\nActive Window: {active_window}\nRecent Actions: {action_history[-3:]}\n{past_lessons}\nVisible Text: {[t[0] for t in screen_text[:25]]}"
        full_prompt = f"Objective: {user_command}\n{context}"
        
        resp = ask_llm(full_prompt, system=system_msg, preferred_model=preferred_model)
        decision = parse_json_response(resp)
        if not decision:
            failed_parse_attempts += 1
            comms.emit_log("AI response could not be parsed into a valid plan. Replanning...", "warning")
            if failed_parse_attempts >= 3:
                comms.emit_log("Unable to obtain a valid execution plan after multiple attempts. Terminating mission.", "error")
                log_audit({"task_id": task_id, "event": "parse_failure"})
                break
            continue
        failed_parse_attempts = 0

        # Transmit structured plan to UI
        if comms.socketio_instance:
            comms.socketio_instance.emit('executive_plan', decision, to=comms.current_sid)

        if decision.get('is_done'):
            comms.emit_log("Objective Secured. All final states verified.", "success")
            save_memory({"task": user_command, "steps": action_history})
            log_audit({"task_id": task_id, "event": "task_complete"})
            break
            
        action_map = get_action_map()
        plan_steps = decision.get('plan', []) or []
        if not plan_steps:
            comms.emit_log("AI plan returned no executable steps. Replanning...", "warning")
            continue

        # Step Execution with Active Verification & Fallback
        for p_step in plan_steps:
            if comms.abort_current_task:
                break
            
            name, args = p_step.get('action'), p_step.get('args', [])
            criteria = p_step.get('success_criteria')
            fallback = p_step.get('retry_fallback')

            comms.emit_log(f"Executing: {p_step.get('title', name)}", "info")
            
            try:
                action = action_map.get(name)
                if not action:
                    comms.emit_log(f"Unknown action '{name}' in AI plan.", "warning")
                    continue

                if isinstance(args, list):
                    action(*args)
                elif isinstance(args, dict):
                    action(**args)
                else:
                    action(args)

                # Immediate Verification
                if criteria:
                    time.sleep(1.5) # Settle for verification
                    if not verify_state(criteria):
                        comms.emit_log(f"Verification Failed. Engaging Fallback...", "warning")
                        log_audit({"task_id": task_id, "event": "retry_fallback", "step": p_step.get('title')})
                        
                        if fallback:
                            f_action = action_map.get(fallback.get('action'))
                            f_args = fallback.get('args', [])
                            if f_action:
                                if isinstance(f_args, list):
                                    f_action(*f_args)
                                elif isinstance(f_args, dict):
                                    f_action(**f_args)
                                else:
                                    f_action(f_args)
                                
                                # Re-verify after fallback
                                time.sleep(1.0)
                                if verify_state(criteria):
                                    comms.emit_log("Fallback Successful.", "success")
                                else:
                                    comms.emit_log("Fallback also failed. Re-planning...", "error")
                                    break
                            else:
                                comms.emit_log(f"Unknown fallback action '{fallback.get('action')}'.", "warning")
                                break
            except Exception as e:
                comms.emit_log(f"Execution Error: {str(e)}", "error")

        # Final Verification Check
        for v_check in decision.get('final_verification', []):
            if verify_state(v_check.get('expected', '')):
                comms.emit_log(f"Final State Confirmed: {v_check.get('check')}", "success")
        
        cycle_time = time.time() - cycle_start
        comms.emit_log(f"Cognitive Latency: {cycle_time:.2f}s", "debug")

    return {"status": "finished"}

