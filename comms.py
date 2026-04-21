import threading

# ---------- Global Variables for User Interaction ----------
socketio_instance = None
current_sid = None
user_interaction_event = threading.Event()
user_interaction_response = None
user_approval_event = threading.Event()
user_approval_response = None
abort_current_task = False 

def set_socketio(sio, sid):
    global socketio_instance, current_sid, abort_current_task
    socketio_instance = sio
    current_sid = sid
    abort_current_task = False 

def emit_log(message, status="info"):
    global socketio_instance, current_sid
    if socketio_instance and current_sid:
        socketio_instance.emit('agent_log', {'message': message, 'status': status}, to=current_sid)
