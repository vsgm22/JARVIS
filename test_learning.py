"""Testa o aprendizado do modelo próprio. Uso: python test_learning.py CAMINHO_DO_BINARIO"""
import asyncio, json, os, sqlite3, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
from jarvis import client
import mock_ollama

binary = str(Path(sys.argv[1]).resolve())
URL = "wss://127.0.0.1:18771"

def setup(llm=None):
    home = Path(tempfile.mkdtemp())
    cfg = {"llm": llm or {"enabled": False}, "allowed_folders": [],
           "apps": {"editor": {"open": "/bin/true", "process": "true"}}}
    (home / "config.json").write_text(json.dumps(cfg))
    return home, {**os.environ, "JARVIS_HOME": str(home)}

def start(env):
    p = subprocess.Popen([binary, "serve", "18771"], env=env, stdout=subprocess.PIPE, text=True)
    p.stdout.readline()
    return p

def stop(p):
    p.terminate(); p.wait()

async def say(ws, text):
    return await client.request(ws, "say", timeout=30, text=text)

def expect(reply, part, source=None):
    assert part in reply["text"], (part, reply)
    if source:
        assert reply["source"] == source, (source, reply)

async def identity(env):
    out = subprocess.run([binary, "code"], env=env, capture_output=True, text=True, check=True).stdout.splitlines()
    return await client.pair(URL, out[0].split()[-1], out[1].split()[-1], "teste")

class Conn:
    def __init__(self, ident): self.ident = ident
    async def __aenter__(self):
        self.ctx = client.pinned(URL, self.ident["fingerprint"])
        self.ws = await self.ctx.__aenter__()
        await client.login(self.ws, self.ident)
        return self.ws
    async def __aexit__(self, *a): await self.ctx.__aexit__(*a)

def examples(home):
    return sqlite3.connect(home / "jarvis.db").execute("SELECT count(*) FROM examples WHERE action!='!'").fetchone()[0]

def regex_teacher():
    home, env = setup()
    server = start(env)
    async def main():
        ident = await identity(env)
        async with Conn(ident) as ws:
            for phrase in ("Abra o editor", "Abre o editor", "Abrir o editor"):
                expect(await say(ws, phrase), "Aberto", "intents")
            for phrase in ("Quanta RAM está em uso?", "Quanto de RAM está usando?", "Uso de RAM"):
                expect(await say(ws, phrase), "RAM em uso", "intents")
            expect(await say(ws, "bota o editor"), "Aberto", "aprendizado")        # frase que nenhuma regra conhece
            expect(await say(ws, "como está a RAM"), "RAM em uso", "aprendizado")
            expect(await say(ws, "qual é a capital da França"), "Não entendi", "intents")  # não chuta
            expect(await say(ws, "ensine: ligue o som => apps_open editor"), "Aprendi")
            expect(await say(ws, "ligue o som"), "Aberto", "aprendizado")
            expect(await say(ws, "ligue o som por favor"), "Aberto", "aprendizado")
            expect(await say(ws, "ensine: encerre o som => apps_close editor"), "Aprendi")
            r = await say(ws, "encerre o som")
            assert "confirm" in r and r["source"] == "aprendizado", r                 # nível 2 ainda confirma
            expect(await say(ws, "ligue o som"), "Aberto", "aprendizado")
            expect(await say(ws, "errado"), "Desculpe")
            expect(await say(ws, "ligue o som"), "Não entendi")                      # frase bloqueada
            before = examples(home)
            expect(await say(ws, "Anote que isto foi um engano"), "Anotado", "intents")
            assert examples(home) == before + 1
            expect(await say(ws, "errado"), "esqueci")
            assert examples(home) == before
        print("OK aprende com as regras, com ensino direto, não chuta, confirma nível 2 e aceita correção")
        return ident
    try:
        ident = asyncio.run(main())
    finally:
        stop(server)
    server = start(env)
    async def again():
        async with Conn(ident) as ws:
            expect(await say(ws, "bota o editor"), "Aberto", "aprendizado")
        print("OK o aprendizado persiste após reiniciar")
    try:
        asyncio.run(again())
    finally:
        stop(server)

def llm_teacher():
    home, env = setup()
    script = {"bota o editor pra rodar": ("apps_open", {"name": "editor"}),
              "manda ver no editor": ("apps_open", {"name": "editor"}),
              "solta o editor": ("apps_open", {"name": "editor"}),
              "me diz a ram": ("system_ram", {}), "como anda a ram": ("system_ram", {}), "ram agora": ("system_ram", {})}
    port, seen = mock_ollama.start(script)
    cfg = json.loads((home / "config.json").read_text())
    cfg["llm"] = {"enabled": True, "host": "127.0.0.1", "port": port, "model": "teste"}
    (home / "config.json").write_text(json.dumps(cfg))
    server = start(env)
    async def main():
        ident = await identity(env)
        async with Conn(ident) as ws:
            for phrase in script:
                expect(await say(ws, phrase), "Resultado", "llm")
            calls = len(seen)
            expect(await say(ws, "bota o editor"), "Aberto", "aprendizado")
            expect(await say(ws, "dá a ram"), "RAM em uso", "aprendizado")
            assert len(seen) == calls, "o modelo de linguagem não deveria ter sido chamado"
        print("OK o modelo de linguagem ensina e o modelo próprio assume sem chamá-lo")
        return ident
    try:
        ident = asyncio.run(main())
    finally:
        stop(server)
    cfg["llm"] = {"enabled": False}
    (home / "config.json").write_text(json.dumps(cfg))
    server = start(env)
    async def offline():
        async with Conn(ident) as ws:
            expect(await say(ws, "solta o editor agora"), "Aberto", "aprendizado")
        print("OK sem o modelo de linguagem, o que foi aprendido continua funcionando")
    try:
        asyncio.run(offline())
    finally:
        stop(server)

regex_teacher()
llm_teacher()
