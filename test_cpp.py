"""Testa o binário C++ com o cliente Python. Uso: python test_cpp.py CAMINHO_DO_BINARIO"""
import asyncio, os, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
from jarvis import client
from websockets.exceptions import ConnectionClosed

binary = str(Path(sys.argv[1]).resolve())
env = {**os.environ, "JARVIS_HOME": tempfile.mkdtemp()}
url = "wss://127.0.0.1:18765"

def cli(*args):
    return subprocess.run([binary, *args], env=env, capture_output=True, text=True, check=True).stdout

def new_code():
    lines = cli("code").splitlines()
    return lines[0].split()[-1], lines[1].split()[-1]

async def denied(coro):
    try:
        await coro
    except (PermissionError, ConnectionError, ConnectionClosed):
        return
    raise AssertionError("deveria ter sido recusado")

async def main():
    fp, code = new_code()
    a = await client.pair(url, fp, code, "a")
    await denied(client.pair(url, fp, code, "reuso"))
    await denied(client.pair(url, "0" * 64, new_code()[1], "cert errado"))
    b = await client.pair(url, fp, new_code()[1], "b")
    for bad in ({**a, "device_id": "x"}, {**a, "private_key": b["private_key"]}):
        async with client.pinned(url, fp) as ws:
            await denied(client.login(ws, bad))
    print("OK pareamento e recusas")
    async with client.pinned(url, fp) as ws:
        await client.login(ws, a)
        assert (await client.request(ws, "heartbeat"))["type"] == "heartbeat_ack"
        await asyncio.sleep(1.5)
        await denied(client.request(ws, "heartbeat"))
    async with client.pinned(url, fp) as ws:
        await client.login(ws, a)
        print("OK queda detectada e reconexao")
        cli("revoke", a["device_id"])
        await denied(client.request(ws, "heartbeat"))
    async with client.pinned(url, fp) as ws:
        await denied(client.login(ws, a))
    print("OK revogacao")

server = subprocess.Popen([binary, "serve", "18765", "800"], env=env, stdout=subprocess.PIPE, text=True)
try:
    server.stdout.readline()
    asyncio.run(main())
finally:
    server.terminate()
    server.wait()
