<div align="center">
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0f0c29,50:302b63,100:24243e&height=200&section=header&text=OmniDesk%20AI&fontSize=72&fontColor=ffffff&fontAlignY=38&desc=Control%20Your%20Desktop%20With%20Words&descAlignY=58&descSize=20&descColor=a78bfa&animation=fadeIn" width="100%"/>

<br/>

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-Web%20Server-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com)
[![License](https://img.shields.io/badge/License-MIT-a78bfa?style=for-the-badge)](LICENSE)
[![Cost](https://img.shields.io/badge/Cost-Zero%20%24-22c55e?style=for-the-badge&logo=cashapp&logoColor=white)](/)
[![Status](https://img.shields.io/badge/Status-Active-a78bfa?style=for-the-badge)](/)

</div>

<br/>

> **A self-hosted, zero-cost AI agent that lets you control your entire desktop remotely — from any mobile browser — using plain English.**

<br/>

---
 
## 🌌 What Is OmniDesk AI?
 
OmniDesk AI turns your PC into a remote-controlled intelligent agent. Type a command on your phone — like *"Open Chrome and search for AI news"* — and watch it happen on your desktop in real time.
 
No subscriptions. No cloud lock-in. No predefined shortcuts. Full desktop access, powered by state-of-the-art LLMs, running entirely under your control.
 
```
📱 Your Phone  ──HTTPS──▶  🖥️ Your Desktop  ──actions──▶  ✅ Done
  "Open Notepad           Flask + LLM                    Notepad opens,
   and type hello"        plans & executes               "hello" typed
```
 
---
 
## ✨ Feature Highlights
 
| Feature | Description |
|---|---|
| 🧠 **Multi-LLM Brain** | Switch between 6 models — Groq, AIMLAPI, NVIDIA NIM × 3, or local Ollama |
| 🔁 **Auto-Failover** | If one model hits a rate limit, the next takes over seamlessly |
| 📺 **Live Screen Stream** | Real-time desktop view at ~2 FPS, streamed to your mobile browser |
| 🖱️ **OCR Click** | *"Click on the Settings button"* — agent finds it via text recognition and clicks |
| 🖼️ **Image Reference Click** | Upload a screenshot of an icon; agent locates and clicks it on screen |
| 🔧 **Self-Healing Loop** | Failed actions trigger auto-replanning or a recovery prompt on your phone |
| 💬 **Clarification Prompts** | Ambiguous commands trigger a modal on mobile asking for missing details |
| 📊 **PPT Auto-Creation** | *"Make a 5-slide deck on climate change"* — PowerPoint opens and fills itself |
| 📧 **Gmail Automation** | Compose and send emails with attachments using a single command |
| 💸 **Completely Free** | Uses free-tier cloud APIs + local Ollama fallback — zero monthly cost |
 
---
 
## 🏗️ Architecture
 
```
┌─────────────────────────────────────────────────┐
│              📱 Mobile Browser                  │
│        (Live view · Commands · Modals)          │
└────────────────────┬────────────────────────────┘
                     │  HTTPS via Cloudflare Tunnel
┌────────────────────▼────────────────────────────┐
│           🐍 Flask Web Server :5000             │
│                                                 │
│  ┌─────────────┐      ┌──────────────────────┐  │
│  │  Socket.IO  │      │   REST Endpoints     │  │
│  │ (live feed, │      │ /execute /models     │  │
│  │  prompts)   │      │ /screenshot          │  │
│  └─────────────┘      └──────────────────────┘  │
│                                                 │
│  ┌──────────────────────────────────────────┐   │
│  │            🧠 LLM Router                │   │
│  │  Groq │ AIMLAPI │ NVIDIA × 3 │ Ollama  │   │
│  └──────────────────────────────────────────┘   │
│                                                 │
│  ┌──────────────────────────────────────────┐   │
│  │           🤖 Agent Core                 │   │
│  │  EasyOCR · OpenCV · PyAutoGUI · MSS     │   │
│  │  PPT Builder · Gmail Automator          │   │
│  │  Self-Healing ReAct Loop                │   │
│  └──────────────────────────────────────────┘   │
└─────────────────────────────────────────────────┘
```
 
---
 
## 🛠️ Tech Stack
 
**AI & LLMs**
- [Groq](https://groq.com) — LLaMA 3.3 70B (ultra-fast inference)
- [AIMLAPI](https://aimlapi.com) — Claude Opus 4
- [NVIDIA NIM](https://build.nvidia.com) — Gemma 4 31B · GLM5 · LLaMA 3.1 405B
- [Ollama](https://ollama.com) — LLaMA 3.2 3B (local fallback, via Docker)
**Backend**
- Python 3.10+ · Flask · Flask-SocketIO (threading mode)
**Automation & Vision**
- PyAutoGUI — mouse & keyboard control
- MSS — fast multi-screen capture
- EasyOCR — on-screen text detection & coordinate mapping
- OpenCV — template matching for image-guided clicks
- Pillow — image processing
**Infrastructure**
- Cloudflare Tunnel — zero-config HTTPS exposure
- Docker — local Ollama container
- python-dotenv — secure credential management
---
 
## 📁 Project Structure
 
```
omniDesk-ai/
├── app.py              # Flask server + Socket.IO handlers
├── agent_core.py       # Automation logic, vision, self-healing loop
├── llm_router.py       # Multi-provider LLM interface with failover
├── dot.env             # API keys (rename to .env)
├── requirements.txt    # All dependencies
├── uploads/            # Temp storage for reference images
└── templates/
    └── index.html      # Mobile-optimized dark UI
```
 
---
 
## 🚀 Quick Start
 
### 1 · Clone & Install
 
```bash
git clone https://github.com/YOUR_USERNAME/omniDesk-ai.git
cd omniDesk-ai
pip install -r requirements.txt
```
 
### 2 · Set Up Local Ollama (Fallback Model)
 
```bash
# Run Ollama in Docker
docker run -d -v ollama_data:/root/.ollama -p 11434:11434 --name ollama ollama/ollama
 
# Pull a small local model
docker exec -it ollama ollama pull llama3.2:3b
```
 
### 3 · Configure API Keys
 
Rename `dot.env` to `.env` and fill in your keys:
 
```ini
# ── Groq (free tier) ──────────────────────────
GROQ_API_KEY=gsk_...
GROQ_MODEL=llama-3.3-70b-versatile
 
# ── AIMLAPI ───────────────────────────────────
AIML_API_KEY=...
AIML_MODEL=claude-opus-4-6
 
# ── NVIDIA NIM ────────────────────────────────
NVIDIA_GOOGLE_API_KEY=nvapi-...
NVIDIA_GOOGLE_MODEL=google/gemma-4-31b-it
 
NVIDIA_GLM_API_KEY=nvapi-...
NVIDIA_GLM_MODEL=z-ai/glm5
 
NVIDIA_LLAMA_API_KEY=nvapi-...
NVIDIA_LLAMA_MODEL=meta/llama-3.1-405b-instruct
 
# ── Local Ollama ──────────────────────────────
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b
```
 
### 4 · Launch
 
```bash
# Terminal 1 — start the agent server
python app.py
 
# Terminal 2 — expose via HTTPS tunnel
cloudflared tunnel --url http://localhost:5000
```
 
Open the `https://*.trycloudflare.com` URL on your phone. Done. 🎉
 
---
 
## 📲 Usage Examples
 
```
💬 "Open Notepad and type 'Meeting at 3 PM'"
   → Notepad launches, text typed automatically
 
💬 "Open Chrome and search for latest AI news"
   → Chrome opens, Google search performed
 
💬 "Make a 5-slide PPT about renewable energy"
   → PowerPoint opens, AI writes and fills every slide, saves to Desktop
 
💬 "Send email to boss@company.com — subject: Report, body: Please find attached"
   → Gmail composes and sends (assumes you're logged in to Chrome)
 
📎 [Upload icon screenshot] "Click on the attached icon"
   → Agent locates the icon on screen via template matching and clicks it
```
 
---
 
## ⚠️ Limitations
 
- PowerPoint & Chrome must be installed for high-level GUI tasks
- Gmail automation assumes you're already signed into Google in Chrome
- OCR accuracy depends on screen font/contrast (works well with standard UI)
- Free API tiers have rate limits — Ollama fallback ensures 24/7 availability
- Cloudflare Tunnel URL changes on restart (use a custom domain for persistence)
- The tunnel URL is not password-protected by default — add a token for production
---
 
## 🔮 Roadmap
 
- [ ] 🎙️ Voice input via Web Speech API  
- [ ] ⏰ Task scheduling & recurring automation  
- [ ] 🖥️ Multi-monitor selection  
- [ ] 🎬 Record & replay action sequences  
- [ ] 🔌 MCP server integration  
- [ ] 📱 Native mobile app (WebView wrapper)  
- [ ] 🔐 Auth layer with PIN/token protection  
---
 
## 🤝 Contributing
 
Pull requests are welcome! For major changes, please open an issue first to discuss what you'd like to change.
 
1. Fork the repo
2. Create your feature branch: `git checkout -b feature/amazing-feature`
3. Commit changes: `git commit -m 'Add amazing feature'`
4. Push to branch: `git push origin feature/amazing-feature`
5. Open a Pull Request
---
 
## 📄 License
 
Distributed under the **Apache 2.0 License**. See [`LICENSE`](LICENSE) for more information.
 ---
 
<div align="center">
** Built with 🔮 by [Antax Patel](https://github.com/Antaxpatel) **
 
*"Open-source tools + a little Python = a powerful AI agent that rivals commercial offerings."*
 
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:24243e,50:302b63,100:0f0c29&height=100&section=footer" width="100%"/>
</div>
