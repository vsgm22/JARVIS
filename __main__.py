"""Uso: python -m jarvis serve | code | devices | revoke ID | sim-pair ... | sim-run"""
import argparse, asyncio, json, logging, os
from pathlib import Path
from . import client, security
from .server import Server
from .store import Store

def data_folder():
    base = os.environ.get("JARVIS_HOME") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Jarvis"
    folder = Path(base)
    folder.mkdir(parents=True, exist_ok=True)
    return folder

async def serve(folder, port):
    server = Server(Store(folder / "jarvis.db"), folder, port=port)
    await server.start()
    await asyncio.Future()

async def simulate(identity):
    """Reconecta para sempre e informa quem está no comando."""
    while True:
        try:
            async with client.pinned(identity["url"], identity["fingerprint"]) as ws:
                await client.login(ws, identity)
                print("PC disponível: modo principal")
                while True:
                    await client.request(ws, "heartbeat")
                    await asyncio.sleep(3)
        except PermissionError as error:
            print("Acesso negado:", error)
            return
        except Exception as error:
            print("PC indisponível: modo secundário (simulado).", type(error).__name__)
            await asyncio.sleep(3)

def main():
    parser = argparse.ArgumentParser(prog="jarvis")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve").add_argument("--port", type=int, default=8765)
    sub.add_parser("code")
    sub.add_parser("devices")
    sub.add_parser("revoke").add_argument("id")
    p = sub.add_parser("sim-pair")
    for name in ("url", "fingerprint", "code"):
        p.add_argument(name)
    sub.add_parser("sim-run")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    folder = data_folder()
    identity_file = folder / "sim-identity.json"
    store = Store(folder / "jarvis.db")
    try:
        if args.cmd == "serve":
            asyncio.run(serve(folder, args.port))
        elif args.cmd == "code":
            cert, _ = security.ensure_certificate(folder)
            print("Impressão digital:", security.fingerprint(cert))
            print("Código (5 min, uso único):", store.new_code())
        elif args.cmd == "devices":
            for device_id, name, revoked in store.devices():
                print(device_id, name, "REVOGADO" if revoked else "ativo")
        elif args.cmd == "revoke":
            print("Revogado" if store.revoke(args.id) else "ID não encontrado")
        elif args.cmd == "sim-pair":
            identity = asyncio.run(client.pair(args.url, args.fingerprint, args.code, "simulador"))
            identity_file.write_text(json.dumps(identity))
            print("Pareado:", identity["device_id"])
        elif not identity_file.exists():
            print("Faça primeiro o sim-pair.")
        else:
            asyncio.run(simulate(json.loads(identity_file.read_text())))
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
