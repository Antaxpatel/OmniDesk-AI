// ExecutiveOS - Operation Logic
const socket = io();
const desktopStream = document.getElementById('desktop-stream');
const signalDeck = document.getElementById('signal-deck');
const signalText = document.getElementById('signal-text');
const noSignalMask = document.getElementById('no-signal-mask');
const sidLabel = document.getElementById('sid-label');
const liveTag = document.getElementById('live-tag');
const aiTag = document.getElementById('ai-tag');
const priorityTag = document.getElementById('priority-tag');
const riskTag = document.getElementById('risk-tag');
const opsLog = document.getElementById('ops-log');
const taskInput = document.getElementById('task-input');
const modelPicker = document.getElementById('model-picker');
const startBtn = document.getElementById('start-mission-btn');
const abortBtn = document.getElementById('abort-btn');
const attachmentList = document.getElementById('attachment-list');

// Modals
const promptMask = document.getElementById('prompt-mask');
const promptInput = document.getElementById('prompt-input');
const promptDesc = document.getElementById('prompt-desc');
const promptSubmit = document.getElementById('prompt-submit');

const approvalMask = document.getElementById('approval-mask');
const approvalDesc = document.getElementById('approval-desc');
const approvalGrant = document.getElementById('approval-grant');
const approvalDeny = document.getElementById('approval-deny');

let selectedFiles = [];
let currentTaskId = null;

// --- Strategic Intelligence Graph (SIG) Logic ---
let network = null;
let graphNodes = new vis.DataSet([]);
let graphEdges = new vis.DataSet([]);

const graphContainer = document.getElementById('graph-view');
const timelineContainer = document.getElementById('ops-log');
const showTimelineBtn = document.getElementById('show-timeline');
const showGraphBtn = document.getElementById('show-graph');

function initGraph() {
    const container = document.getElementById('sig-network');
    const data = { nodes: graphNodes, edges: graphEdges };
    const options = {
        nodes: {
            shape: 'dot',
            size: 16,
            font: { size: 12, color: '#94a3b8', face: 'Inter' },
            borderWidth: 2,
            shadow: { enabled: true, color: 'rgba(59, 130, 246, 0.2)', size: 10 }
        },
        edges: {
            width: 2,
            color: { color: 'rgba(255, 255, 255, 0.1)', highlight: '#3b82f6' },
            smooth: { type: 'cubicBezier' }
        },
        groups: {
            task: {
                color: { background: '#1e293b', border: '#8b5cf6' },
                size: 24,
                font: { size: 14, color: '#f8fafc', weight: 'bold' }
            },
            action: {
                color: { background: '#0f172a', border: '#3b82f6' }
            }
        },
        physics: {
            stabilization: false,
            barnesHut: { gravitationalConstant: -2000, springLength: 100 }
        },
        interaction: { hover: true, tooltipDelay: 200 }
    };
    network = new vis.Network(container, data, options);
    
    // Initial fetch
    fetchGraphData();
}

async function fetchGraphData() {
    try {
        const res = await fetch('/graph_data');
        const data = await res.json();
        if (data.nodes && data.edges) {
            graphNodes.clear();
            graphEdges.clear();
            graphNodes.add(data.nodes);
            graphEdges.add(data.edges);
        }
    } catch (e) {
        console.error("Graph Sync Failed", e);
    }
}

function updateGraphWithNewLog(msg, status) {
    if (!currentTaskId) return;
    
    // If it's a new task, we might need to refresh or add node
    if (msg.includes("Uplink established") || status === 'success') {
        fetchGraphData();
    }
}

showTimelineBtn.addEventListener('click', () => {
    timelineContainer.style.display = 'block';
    graphContainer.style.display = 'none';
    showTimelineBtn.classList.add('active');
    showGraphBtn.classList.remove('active');
});

showGraphBtn.addEventListener('click', () => {
    timelineContainer.style.display = 'none';
    graphContainer.style.display = 'block';
    showGraphBtn.classList.add('active');
    showTimelineBtn.classList.remove('active');
    if (network) {
        network.fit();
    }
});

// --- System Initialization ---
async function init() {
    try {
        const res = await fetch('/models');
        const data = await res.json();
        data.models.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m;
            opt.textContent = m.toUpperCase();
            modelPicker.appendChild(opt);
        });
    } catch (e) {
        addLog("System Alert: Neural Link Latency", "error");
    }

    setInterval(() => {
        document.getElementById('wall-time').textContent = new Date().toLocaleTimeString();
    }, 1000);

    initGraph();
}

init();

// --- Socket Handlers ---
socket.on('connect', () => {
    signalDeck.classList.add('online');
    signalText.textContent = 'LINK SECURED';
    noSignalMask.style.display = 'none';
    sidLabel.textContent = socket.id.substring(0, 4);
    liveTag.style.display = 'flex';
});

socket.on('disconnect', () => {
    signalDeck.classList.remove('online');
    signalText.textContent = 'LINK LOST';
    noSignalMask.style.display = 'block';
    liveTag.style.display = 'none';
    aiTag.style.display = 'none';
});

socket.on('screenshot', (data) => {
    desktopStream.src = 'data:image/jpeg;base64,' + data.image;
    noSignalMask.style.display = 'none';
});

socket.on('agent_log', (data) => {
    addLog(data.message, data.status);
    updateGraphWithNewLog(data.message, data.status);
});

socket.on('executive_plan', (data) => {
    // Update dashboard with intelligence summary
    aiTag.style.display = 'flex';
    
    if (data.priority) {
        priorityTag.style.display = 'flex';
        priorityTag.innerHTML = `<i class="fas fa-bolt"></i> ${data.priority}`;
    }
    
    if (data.risk && data.risk.level !== 'LOW') {
        riskTag.style.display = 'flex';
        riskTag.innerHTML = `<i class="fas fa-triangle-exclamation"></i> ${data.risk.level} RISK`;
    } else {
        riskTag.style.display = 'none';
    }

    if (data.is_done) {
        showCompletionSignal();
    }
});

function showCompletionSignal() {
    const toast = document.getElementById('success-toast');
    toast.classList.add('active');
    setTimeout(() => {
        toast.classList.remove('active');
    }, 4000);
    
    // Mission Cleanup
    aiTag.style.display = 'none';
    priorityTag.style.display = 'none';
    riskTag.style.display = 'none';
    abortBtn.style.display = 'none';
    fetchGraphData(); // Refresh one last time
}

socket.on('request_approval', (data) => {
    approvalMask.style.display = 'flex';
    approvalDesc.textContent = data.reason;
});

socket.on('new_task', (data) => {
    currentTaskId = `EOS-${Math.floor(Date.now() / 1000)}`;
    opsLog.innerHTML = '';
    aiTag.style.display = 'flex';
    abortBtn.style.display = 'flex'; 
    addLog(`Uplink established for task: ${data.command}`, "info");
    fetchGraphData();
});

socket.on('ask_user', (data) => {
    promptMask.style.display = 'flex';
    promptDesc.textContent = data.question;
    promptInput.focus();
});

// --- UI Interaction Logic ---

function setCommand(cmd) {
    taskInput.value = cmd;
    taskInput.focus();
}

function quickCommand(action) {
    const prompts = {
        'check_email_inbox': 'Check my email inbox and prioritize unread messages',
        'schedule_meeting': 'Schedule a meeting with [participants] at [date/time] for [duration] minutes about [topic]',
        'research_topic': 'Research [topic] and provide an executive briefing',
        'prioritize_tasks': 'Analyze and prioritize my current task list',
        'create_executive_summary': 'Create an executive summary of [document/topic]',
        'book_travel': 'Book business travel to [destination] on [dates] with [preferences]'
    };
    
    if (prompts[action]) {
        setCommand(prompts[action]);
    }
}

taskInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        startBtn.click();
    }
});

function handleFiles(files) {
    selectedFiles = Array.from(files);
    attachmentList.innerHTML = '';
    selectedFiles.forEach(f => {
        const div = document.createElement('div');
        div.className = 'preview-chip';
        if (f.type.startsWith('image/')) {
            const reader = new FileReader();
            reader.onload = (e) => {
                div.innerHTML = `<img src="${e.target.result}">`;
                attachmentList.appendChild(div);
            };
            reader.readAsDataURL(f);
        } else {
            div.textContent = f.name;
            attachmentList.appendChild(div);
        }
    });
}

function addLog(msg, status = "info") {
    let icon = 'fa-info-circle';
    if (status === 'success') icon = 'fa-check-circle';
    else if (status === 'error') icon = 'fa-triangle-exclamation';
    else if (status === 'warning') icon = 'fa-shield-halved';
    else if (status === 'debug') return; 

    const div = document.createElement('div');
    div.className = `log-item status-${status}`;
    div.innerHTML = `
        <span class="log-time">${new Date().toLocaleTimeString()}</span>
        <div class="log-icon"><i class="fas ${icon}"></i></div>
        <div class="log-body">${msg}</div>
    `;
    
    if (opsLog.querySelector('p')) opsLog.innerHTML = '';
    opsLog.prepend(div);
}

// --- Mission Control ---

startBtn.addEventListener('click', async () => {
    const cmd = taskInput.value.trim();
    if (!cmd) return addLog("Objective required for deployment.", "error");

    startBtn.disabled = true;
    startBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> INITIALIZING...';

    const formData = new FormData();
    formData.append('command', cmd);
    formData.append('model', modelPicker.value);
    formData.append('sid', socket.id);
    
    selectedFiles.forEach(file => {
        formData.append('images', file);
    });

    try {
        const res = await fetch('/execute', { method: 'POST', body: formData });
        addLog("Executive Link Established. Monitoring Operation.", "success");
    } catch (e) {
        addLog("Neural Link Failure.", "error");
    } finally {
        startBtn.disabled = false;
        startBtn.textContent = 'INITIATE';
    }
});

abortBtn.addEventListener('click', async () => {
    try {
        await fetch('/abort', { method: 'POST' });
        aiTag.style.display = 'none';
        priorityTag.style.display = 'none';
        riskTag.style.display = 'none';
        abortBtn.style.display = 'none'; // Hide on abort
        addLog("Executive Override: Mission Terminated.", "error");
    } catch (e) {
        console.error("Override signal failed");
    }
});

approvalGrant.addEventListener('click', () => {
    socket.emit('approval_decision', { decision: 'approved' });
    approvalMask.style.display = 'none';
    addLog("Approval Granted. Continuing operation.", "success");
});

approvalDeny.addEventListener('click', () => {
    socket.emit('approval_decision', { decision: 'denied' });
    approvalMask.style.display = 'none';
    addLog("Approval Denied. Operation modified.", "warning");
});

promptSubmit.addEventListener('click', () => {
    const res = promptInput.value.trim();
    if (res) {
        socket.emit('user_response', { response: res });
        promptMask.style.display = 'none';
        promptInput.value = '';
        addLog(`Intelligence Transmitted: ${res}`, "info");
    }
});

promptInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
        event.preventDefault();
        promptSubmit.click();
    }
});
