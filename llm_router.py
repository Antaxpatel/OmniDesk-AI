import os
import requests
from dotenv import load_dotenv
from comms import emit_log

# Load standard .env first, fallback to legacy dot.env if present
dotenv_path = '.env' if os.path.exists('.env') else 'dot.env'
load_dotenv(dotenv_path=dotenv_path)

class LLMRouter:
    def __init__(self):
        self.providers = []

        def add_openai_provider(name, env_prefix, default_model):
            key = os.getenv(f"{env_prefix}_API_KEY")
            base = os.getenv(f"{env_prefix}_BASE_URL")
            model = os.getenv(f"{env_prefix}_MODEL", default_model)
            if key and base:
                if key.startswith("Bearer "):
                    key = key[7:]
                model = model.strip('"').strip("'")
                self.providers.append({
                    "name": name,
                    "type": "openai",
                    "api_key": key,
                    "base_url": base.rstrip('/'),
                    "model": model
                })

        # Provider 1: Groq
        add_openai_provider("Groq", "GROQ", "openai/gpt-oss-120b")
        # Provider 2: AIMLAPI
        add_openai_provider("AIMLAPI", "AIML", "claude-opus-4-6")
        # Provider 3: NVIDIA Gemma 4
        add_openai_provider("NVIDIA Gemma 4", "NVIDIA_GOOGLE", "google/gemma-4-31b-it")
        # Provider 4: NVIDIA GLM 5
        add_openai_provider("NVIDIA GLM 5", "NVIDIA_GLM", "z-ai/glm5")
        # Provider 5: NVIDIA Llama 405B
        add_openai_provider("NVIDIA Llama 405B", "NVIDIA_LLAMA", "meta/llama-3.1-405b-instruct")

        # Provider 6: Local Ollama
        ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
        self.providers.append({
            "name": "Local Ollama",
            "type": "ollama",
            "base_url": ollama_url.rstrip('/'),
            "model": ollama_model
        })

    def ask(self, prompt, preferred_provider=None, system=""):
        providers_to_try = self.providers[:]
        if preferred_provider:
            for i, p in enumerate(providers_to_try):
                if p["name"] == preferred_provider:
                    providers_to_try.insert(0, providers_to_try.pop(i))
                    break

        errors = []
        for provider in providers_to_try:
            try:
                if provider["type"] == "openai":
                    text = self._call_openai(provider, prompt, system)
                    return text, provider["name"], None
                elif provider["type"] == "ollama":
                    # Senior Lead Fix: Check if Ollama is actually reachable
                    try:
                        text = self._call_ollama(provider, prompt, system)
                        return text, provider["name"], None
                    except Exception as e:
                        if "Local Ollama" in provider["name"]:
                            emit_log("Local Docker Engine is OFFLINE. Skipping local model.", "error")
                        raise e
            except Exception as e:
                errors.append(f"{provider['name']}: {str(e)}")
                continue

        raise Exception(" | ".join(errors))

    def _call_openai(self, provider, prompt, system):
        headers = {
            "Authorization": f"Bearer {provider['api_key']}",
            "Content-Type": "application/json"
        }
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": provider["model"],
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 4096
        }

        if "integrate.api.nvidia.com/v1/chat/completions" in provider["base_url"]:
            url = provider["base_url"]
        else:
            url = f"{provider['base_url']}/chat/completions"

        resp = requests.post(url, json=payload, headers=headers, timeout=60)
        if resp.status_code == 200:
            return resp.json()["choices"][0]["message"]["content"]
        else:
            try:
                err = resp.json().get("error", {}).get("message", resp.text)
            except:
                err = resp.text[:200]
            raise Exception(f"HTTP {resp.status_code}: {err}")

    def _call_ollama(self, provider, prompt, system):
        full_prompt = f"{system}\n\n{prompt}" if system else prompt
        payload = {
            "model": provider["model"],
            "prompt": full_prompt,
            "stream": False,
            "options": {"temperature": 0.1}
        }
        url = f"{provider['base_url']}/api/generate"
        resp = requests.post(url, json=payload, timeout=120)
        if resp.status_code == 200:
            return resp.json().get("response", "")
        else:
            raise Exception(f"HTTP {resp.status_code}: {resp.text}")

    def get_available_models(self):
        return [p["name"] for p in self.providers]