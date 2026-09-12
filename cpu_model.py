"""Run the trained GGUF adapter on a private, CPU-only llama.cpp process."""
import atexit
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


class CpuModel:
    def __init__(self):
        root = Path(__file__).parent / "models"
        self.base = Path(os.getenv("MAHORAGA_GGUF_MODEL", str(root / "qwen2.5-3b-instruct-q4_k_m.gguf")))
        self.adapter = Path(os.getenv("MAHORAGA_GGUF_ADAPTER", str(root / "mahoraga-lora-f16.gguf")))
        self.process = None
        self.loaded = False
        self.last_seconds = None
        self.port = int(os.getenv("MAHORAGA_MODEL_PORT", "8081"))
        atexit.register(self.close)

    def request(self, route, body=None, timeout=5):
        data = json.dumps(body).encode() if body is not None else None
        req = Request(f"http://127.0.0.1:{self.port}{route}", data=data,
                      headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=timeout) as response:
            return json.load(response)

    def load(self):
        if self.loaded and self.process.poll() is None:
            return True
        if not self.base.is_file() or not self.adapter.is_file():
            raise FileNotFoundError("CPU base model or trained GGUF adapter is missing")
        self.close()
        binary = os.getenv("MAHORAGA_LLAMA_SERVER", "llama-server")
        threads = os.getenv("MAHORAGA_MODEL_THREADS", "2")
        self.process = subprocess.Popen([
            binary, "--model", str(self.base), "--lora", str(self.adapter),
            "--host", "127.0.0.1", "--port", str(self.port),
            "--threads", threads, "--threads-batch", threads,
            "--ctx-size", "2048", "--parallel", "1", "--n-gpu-layers", "0",
            "--no-webui", "--no-warmup",
        ], creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("CPU model process stopped while loading")
            try:
                if self.request("/health").get("status") == "ok":
                    adapters = self.request("/lora-adapters")
                    if len(adapters) != 1 or adapters[0].get("scale") != 1:
                        self.close()
                        raise RuntimeError("Trained adapter was not activated")
                    self.loaded = True
                    return True
            except (URLError, TimeoutError):
                pass
            time.sleep(0.25)
        self.close()
        raise TimeoutError("CPU model did not become ready")

    def choose(self, prompt):
        if not self.loaded or self.process.poll() is not None:
            raise RuntimeError("CPU model is not running")
        started = time.monotonic()
        response = self.request("/v1/chat/completions", {
            "messages": [
                {"role": "system", "content": "You are a combat AI. Respond with ONLY a single integer 0-4."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "max_tokens": 1,
            "grammar": "root ::= [0-4]",
            "cache_prompt": True,
        }, timeout=90)
        self.last_seconds = round(time.monotonic() - started, 3)
        return response["choices"][0]["message"]["content"].strip()

    def close(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.loaded = False
