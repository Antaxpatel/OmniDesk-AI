import base64
import io
import os
import queue
import threading
import time
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
from PIL import Image, ImageDraw
import mss
from werkzeug.utils import secure_filename
from comms import set_socketio, emit_log, abort_current_task
from agent_core import execute_task_interactive, last_action_point, last_action_lock
from llm_router import LLMRouter

# ---------- Configuration ----------
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'change-this-to-a-random-secret')
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# ---------- Screenshot Streaming ----------
screenshot_queue = queue.Queue(maxsize=5)
stop_streaming = False

def screenshot_capture_thread():
    global stop_streaming
    import cv2
    import numpy as np
    
    with mss.mss() as sct:
        while not stop_streaming:
            from agent_core import last_action_point, last_action_lock
            # [OPTIMIZATION] Throttled capture during idle
            capture_delay = 1.0 # Slower if idle
            if last_action_point: capture_delay = 0.2 # Faster during action
            
            monitor = sct.monitors[1]
            sct_img = sct.grab(monitor)
            
            # [OPTIMIZATION] Fast CV2 processing instead of PIL
            img_np = np.array(sct_img)
            img_small = cv2.resize(img_np, (800, 450)) 
            
            with last_action_lock:
                if last_action_point:
                    lx, ly = last_action_point
                    scale_x = 800 / monitor['width']
                    scale_y = 450 / monitor['height']
                    cv2.circle(img_small, (int(lx*scale_x), int(ly*scale_y)), 10, (125, 211, 252), 2)
                    cv2.circle(img_small, (int(lx*scale_x), int(ly*scale_y)), 3, (125, 211, 252), -1)

            _, buffer = cv2.imencode('.jpg', img_small, [cv2.IMWRITE_JPEG_QUALITY, 50])
            img_base64 = base64.b64encode(buffer).decode('utf-8')
            
            try:
                screenshot_queue.put_nowait(img_base64)
            except queue.Full:
                pass
            time.sleep(capture_delay)

@socketio.on('connect')
def handle_connect():
    global stop_streaming
    if not hasattr(app, 'capture_thread') or not app.capture_thread.is_alive():
        stop_streaming = False
        app.capture_thread = threading.Thread(target=screenshot_capture_thread, daemon=True)
        app.capture_thread.start()
    socketio.start_background_task(send_screenshots)

def send_screenshots():
    while True:
        try:
            img_base64 = screenshot_queue.get(timeout=1)
            socketio.emit('screenshot', {'image': img_base64})
        except queue.Empty:
            pass
        socketio.sleep(0.1)

@socketio.on('user_response')
def on_user_response(data):
    from comms import user_interaction_response, user_interaction_event
    import comms
    comms.user_interaction_response = data.get('response')
    comms.user_interaction_event.set()

@socketio.on('approval_decision')
def on_approval_decision(data):
    from comms import user_approval_response, user_approval_event
    import comms
    comms.user_approval_response = data.get('decision') # 'approved' or 'denied'
    comms.user_approval_event.set()

# ---------- Routes ----------
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/models')
def list_models():
    router = LLMRouter()
    return jsonify({'models': router.get_available_models()})

@app.route('/execute', methods=['POST'])
def execute():
    command = request.form.get('command', '')
    model = request.form.get('model', None)
    sid = request.form.get('sid', None)
    uploaded_images = request.files.getlist('images')
    image_paths = []
    for img_file in uploaded_images:
        if img_file.filename:
            filename = secure_filename(img_file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            img_file.save(filepath)
            image_paths.append(filepath)

    set_socketio(socketio, sid)
    socketio.emit('new_task', {'command': command}, room=sid)
    
    # Run agent in background so HTTP doesn't time out
    def background_task(cmd, paths, pref_model):
        try:
            execute_task_interactive(cmd, paths, preferred_model=pref_model)
        except Exception as e:
            emit_log(f"Fatal System Error: {str(e)}", "error")

    socketio.start_background_task(background_task, command, image_paths, model)
    
    return jsonify({
        'status': 'processing', 
        'result': 'Task transmitted to quantum processor. Check Operation Stream for real-time progress.'
    })

@app.route('/abort', methods=['POST'])
def abort():
    import comms
    comms.abort_current_task = True
    return jsonify({'status': 'aborted', 'message': 'Termination signal broadcasted.'})

@app.route('/screenshot')
def get_screenshot():
    from flask import request
    x = request.args.get('x', type=int)
    y = request.args.get('y', type=int)
    w = request.args.get('w', type=int)
    h = request.args.get('h', type=int)

    with mss.mss() as sct:
        if None not in (x, y, w, h):
            # Capture specific region
            region = {'left': x, 'top': y, 'width': w, 'height': h}
            img = sct.grab(region)
            pil_img = Image.frombytes("RGB", img.size, img.bgra, "raw", "BGRX")
        else:
            # Capture full screen
            monitor = sct.monitors[1]
            img = sct.grab(monitor)
            pil_img = Image.frombytes("RGB", img.size, img.bgra, "raw", "BGRX")
        
        # Add visual overlay for the last action
        if last_action_point and None in (x, y, w, h): # Only overlay on full screen for now
            draw = ImageDraw.Draw(pil_img)
            lx, ly = last_action_point
            radius = 15
            draw.ellipse([lx-radius, ly-radius, lx+radius, ly+radius], outline="#3b82f6", width=2)
            draw.ellipse([lx-4, ly-4, lx+4, ly+4], fill="#3b82f6")
            
        pil_img.thumbnail((800, 800))
        buffered = io.BytesIO()
        pil_img.save(buffered, format="JPEG", quality=70)
        img_base64 = base64.b64encode(buffered.getvalue()).decode('utf-8')
    return jsonify({'image': img_base64})

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)