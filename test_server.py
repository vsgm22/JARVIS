import asyncio
import pytest
from websockets.exceptions import ConnectionClosed
from jarvis import client, security
from jarvis.server import Server
from jarvis.store import Store

def run(tmp_path, scenario):
    async def main():
        store = Store(tmp_path / "t.db")
        server = Server(store, tmp_path, host="127.0.0.1", port=0, timeout=0.5)
        await server.start()
        url = f"wss://127.0.0.1:{server.port}"
        fp = security.fingerprint(tmp_path / "cert.pem")
        try:
            await scenario(server, store, url, fp)
        finally:
            await server.stop()
    asyncio.run(main())

def test_pareamento_uso_unico_e_certificado(tmp_path):
    async def s(server, store, url, fp):
        code = store.new_code()
        await client.pair(url, fp, code, "a")
        with pytest.raises(PermissionError):
            await client.pair(url, fp, code, "b")
        with pytest.raises(ConnectionError):
            await client.pair(url, "0" * 64, store.new_code(), "c")
        with pytest.raises(PermissionError):
            await client.pair(url, fp, store.new_code(ttl=-1), "d")
    run(tmp_path, s)

def test_recusa_sem_pareamento_e_chave_errada(tmp_path):
    async def s(server, store, url, fp):
        a = await client.pair(url, fp, store.new_code(), "a")
        b = await client.pair(url, fp, store.new_code(), "b")
        for bad in ({**a, "device_id": "inexistente"}, {**a, "private_key": b["private_key"]}):
            async with client.pinned(url, fp) as ws:
                with pytest.raises(PermissionError):
                    await client.login(ws, bad)
    run(tmp_path, s)

def test_revogacao(tmp_path):
    async def s(server, store, url, fp):
        a = await client.pair(url, fp, store.new_code(), "a")
        async with client.pinned(url, fp) as ws:
            await client.login(ws, a)
            store.revoke(a["device_id"])
            with pytest.raises(ConnectionClosed):
                await client.request(ws, "heartbeat")
        async with client.pinned(url, fp) as ws:
            with pytest.raises(PermissionError):
                await client.login(ws, a)
    run(tmp_path, s)

def test_queda_e_reconexao(tmp_path):
    async def s(server, store, url, fp):
        a = await client.pair(url, fp, store.new_code(), "a")
        async with client.pinned(url, fp) as ws:
            await client.login(ws, a)
            assert a["device_id"] in server.online
            await asyncio.sleep(1)  # sem sinal de vida
            assert a["device_id"] not in server.online
        async with client.pinned(url, fp) as ws:
            assert (await client.login(ws, a))["type"] == "welcome"
    run(tmp_path, s)
