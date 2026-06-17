import os
import requests
from dotenv import load_dotenv
from comms import emit_log

# Load standard .env first, fallback to legacy dot.env if present
dotenv_path = ".env" if os.path.exists(".env") else "dot.env"
load_dotenv(dotenv_path=dotenv_path)


class LLMRouter:
    def __init__(self):
        self.providers = []

        # Local Ollama only
        ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        ollama_model = os.getenv("OLLAMA_MODEL", "llama3.1:8b")

        self.providers.append({
            "name": "Local Ollama",
            "type": "ollama",
            "base_url": ollama_url.rstrip("/"),
            "model": ollama_model
        })

    def ask(self, prompt, preferred_provider=None, system=""):
        provider = self.providers[0]

        try:
            text = self._call_ollama(provider, prompt, system)
            return text, provider["name"], None

        except Exception as e:
            emit_log(
                "Local Ollama is OFFLINE or the model is unavailable. "
                "Make sure Ollama is running and llama3.1:8b is installed.",
                "error"
            )
            raise Exception(f"{provider['name']}: {str(e)}")

    def _call_ollama(self, provider, prompt, system):
        full_prompt = f"{system}\n\n{prompt}" if system else prompt

        payload = {
            "model": provider["model"],
            "prompt": full_prompt,
            "stream": False,
            "options": {
                "temperature": 0.1
            }
        }

        url = f"{provider['base_url']}/api/generate"

        resp = requests.post(url, json=payload, timeout=120)

        if resp.status_code == 200:
            return resp.json().get("response", "")

        raise Exception(f"HTTP {resp.status_code}: {resp.text}")

    def get_available_models(self):
        return [p["name"] for p in self.providers]
