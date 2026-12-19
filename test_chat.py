"""Testa `jarvis chat` (terminal) com um Ollama simulado. Uso: python test_chat.py CAMINHO_DO_BINARIO"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
import mock_ollama

script = {"um": ("memory_forget", {"id": "1"}),
          "dois": ("memory_remember", {"text": "gosto de café"}),
          "tres": ("memory_recall", {"query": ""}),
          "quatro": ("system_ram", {}),
          "cinco": ("apps_open", {"name": "cmd"})}
port, seen = mock_ollama.start(script)
home = tempfile.mkdtemp()
Path(home, "config.json").write_text(json.dumps({"llm": {"enabled": True, "model": "teste"}, "apps": {}}))
env = {**os.environ, "JARVIS_HOME": home, "JARVIS_OLLAMA_PORT": str(port)}
out = subprocess.run([sys.argv[1], "chat"], env=env, input="um\nn\ndois\ntres\nquatro\ncinco\nsair\n",
                     text=True, encoding="utf-8", capture_output=True, check=True, timeout=30).stdout
assert "Cancelado." in out, out
assert "Resultado: Anotado" in out and "gosto de café" in out, out
assert "RAM em uso" in out, out
assert "programa nao autorizado" in out, out
print("OK confirmação recusada, memória, RAM e lista de aplicativos")
