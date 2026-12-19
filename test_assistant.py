"""Testa o assistente pelo protocolo do servidor. Uso: python test_assistant.py CAMINHO_DO_BINARIO"""
import asyncio, json, os, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
from jarvis import client
import mock_ollama

binary = str(Path(sys.argv[1]).resolve())
URL = "wss://127.0.0.1:18770"

def setup(llm=None):
    home = Path(tempfile.mkdtemp())
    docs = home / "docs"
    docs.mkdir()
    (docs / "relatório_final.txt").write_text("x")
    (home / "segredo.txt").write_text("x")
    cfg = {"llm": llm or {"enabled": False}, "allowed_folders": [str(docs)],
           "apps": {"editor": {"open": "/bin/true", "process": "true"}}}
    (home / "config.json").write_text(json.dumps(cfg))
    return home, docs, {**os.environ, "JARVIS_HOME": str(home)}

def start(env):
    p = subprocess.Popen([binary, "serve", "18770"], env=env, stdout=subprocess.PIPE, text=True)
    p.stdout.readline()
    return p

def stop(p):
    p.terminate(); p.wait()

async def say(ws, text, **kw):
    return await client.request(ws, "say", timeout=30, text=text)

def has(reply, *parts):
    for part in parts:
        assert part in reply["text"], (part, reply)

async def identity(env):
    out = subprocess.run([binary, "code"], env=env, capture_output=True, text=True, check=True).stdout.splitlines()
    return await client.pair(URL, out[0].split()[-1], out[1].split()[-1], "teste")

async def connect(ident):
    ws = client.pinned(URL, ident["fingerprint"])
    sock = await ws.__aenter__()
    await client.login(sock, ident)
    return ws, sock

def scenario_intents():
    home, docs, env = setup()
    server = start(env)
    async def main():
        ident = await identity(env)
        ctx, ws = await connect(ident)
        has(await say(ws, "Jarvis?"), "À sua disposição.")
        has(await say(ws, "Lembre que meu aniversário é em 12 de março"), "Anotado")
        has(await say(ws, "O que você sabe sobre aniversário?"), "12 de março")
        has(await say(ws, "Quanta memória RAM está sendo usada?"), "RAM em uso")
        has(await say(ws, "Abra o editor"), "Aberto")
        has(await say(ws, "Abra o terminal"), "programa nao autorizado")
        r = await say(ws, "Feche o editor")
        assert "confirm" in r, r                       # nível 2 exige confirmação
        has(await client.request(ws, "confirm", id=r["confirm"]["id"], yes=False), "Cancelado.")
        has(await client.request(ws, "confirm", id=r["confirm"]["id"], yes=True), "não existe")  # id já usado
        r = await say(ws, "Apague a memória 1")
        assert "confirm" in r, r
        has(await client.request(ws, "confirm", id=r["confirm"]["id"], yes=True), "Feito. Apagado.")
        has(await say(ws, "O que você sabe sobre aniversário?"), "Nada encontrado")
        has(await say(ws, "Encontre o documento relatorio final"), "relatório_final.txt")
        has(await say(ws, "Encontre o arquivo segredo"), "Nenhum arquivo")
        has(await say(ws, "blablabla"), "Não entendi")
        has(await say(ws, "Anote que prefiro café sem açúcar"), "Anotado")
        await ctx.__aexit__(None, None, None)
        print("OK intenções, permissões, confirmação e pastas autorizadas")
        return ident
    try:
        ident = asyncio.run(main())
    finally:
        stop(server)
    server = start(env)                                 # reinicia: a memória deve persistir
    async def again():
        ctx, ws = await connect(ident)
        has(await say(ws, "O que você sabe sobre café?"), "café sem açúcar")
        await ctx.__aexit__(None, None, None)
        print("OK memória persistente após reiniciar")
    try:
        asyncio.run(again())
    finally:
        stop(server)

def scenario_llm():
    home, docs, env = setup()
    script = {"anote que gosto de jazz": ("memory_remember", {"text": "gosto de jazz"}),
              "liste /etc": ("files_list", {"folder": "/etc"}),
              "liste docs": ("files_list", {"folder": str(docs)}),
              "o que sei": ("memory_recall", {"query": "jazz"}),
              "feche o editor": ("apps_close", {"name": "editor"})}
    port, seen = mock_ollama.start(script)
    cfg = json.loads((home / "config.json").read_text())
    cfg["llm"] = {"enabled": True, "host": "127.0.0.1", "port": port, "model": "teste"}
    (home / "config.json").write_text(json.dumps(cfg))
    server = start(env)
    async def main():
        ident = await identity(env)
        ctx, ws = await connect(ident)
        r = await say(ws, "anote que gosto de jazz")
        has(r, "Resultado: Anotado"); assert r["source"] == "llm"
        has(await say(ws, "liste /etc"), "fora das pastas permitidas")
        has(await say(ws, "liste docs"), "relatório_final.txt")
        has(await say(ws, "o que sei"), "gosto de jazz")
        r = await say(ws, "feche o editor")
        assert "confirm" in r and r["source"] == "llm", r
        has(await client.request(ws, "confirm", id=r["confirm"]["id"], yes=False), "Cancelado.")
        first, last = seen[0], seen[-1]
        assert first["messages"][0]["role"] == "system" and len(first["tools"]) == 9
        assert len(last["messages"]) > 4, "histórico não foi enviado"
        await ctx.__aexit__(None, None, None)
        print("OK IA via Ollama simulado: ferramentas, pasta fora da lista, confirmação e histórico")
    try:
        asyncio.run(main())
    finally:
        stop(server)

def scenario_llm_down():
    home, docs, env = setup({"enabled": True, "host": "127.0.0.1", "port": 1, "model": "teste"})
    server = start(env)
    async def main():
        ident = await identity(env)
        ctx, ws = await connect(ident)
        r = await say(ws, "Jarvis?")
        has(r, "IA indisponível", "À sua disposição.")
        await ctx.__aexit__(None, None, None)
        print("OK sem IA, o assistente cai para as intenções locais")
    try:
        asyncio.run(main())
    finally:
        stop(server)

scenario_intents()
scenario_llm()
scenario_llm_down()
