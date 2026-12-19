"""Servidor WebSocket: pareamento, autenticação e sinal de vida."""
import asyncio, base64, json, logging, secrets
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from . import security

log = logging.getLogger("jarvis")

class Server:
    def __init__(self, store, folder, host="0.0.0.0", port=8765, timeout=10.0):
        self.store, self.folder = store, folder
        self.host, self.port, self.timeout = host, port, timeout
        self.online = {}  # device_id -> websocket

    async def start(self):
        cert, key = security.ensure_certificate(self.folder)
        self.epoch = self.store.next_epoch()
        self.ws_server = await serve(self.handle, self.host, self.port,
                                     ssl=security.server_context(cert, key),
                                     max_size=64 * 1024)
        self.port = self.ws_server.sockets[0].getsockname()[1]
        log.info("Ouvindo na porta %s, época %s", self.port, self.epoch)

    async def stop(self):
        self.ws_server.close()
        await self.ws_server.wait_closed()

    async def receive(self, ws):
        msg = json.loads(await asyncio.wait_for(ws.recv(), self.timeout))
        if not isinstance(msg, dict) or msg.get("v") != 1:
            raise ValueError("formato ou versão inválida")
        return msg

    async def send(self, ws, type_, **data):
        await ws.send(json.dumps({"v": 1, "type": type_, **data}))

    async def handle(self, ws):
        device_id = None
        try:
            msg = await self.receive(ws)
            if msg["type"] == "pair":
                await self.pair(ws, msg)
                return
            device_id = await self.authenticate(ws, msg)
            if device_id:
                await self.session(ws, device_id)
        except (asyncio.TimeoutError, ConnectionClosed):
            pass
        except (ValueError, KeyError, TypeError) as error:
            log.warning("Mensagem inválida: %s", error)
        finally:
            if device_id and self.online.get(device_id) is ws:
                del self.online[device_id]
                log.info("Desconectado: %s", device_id)

    async def pair(self, ws, msg):
        pem = msg["public_key"].encode()
        key = serialization.load_pem_public_key(pem)
        if not (isinstance(key, ec.EllipticCurvePublicKey) and key.curve.name == "secp256r1"):
            raise ValueError("a chave deve ser ECDSA P-256")
        if not self.store.use_code(str(msg["code"])):
            await self.send(ws, "error", reason="codigo_invalido")
            return
        device_id = self.store.add_device(str(msg["name"])[:60], pem)
        await self.send(ws, "paired", device_id=device_id)

    async def authenticate(self, ws, msg):
        if msg["type"] != "hello":
            raise ValueError("esperado hello")
        device_id, nonce = str(msg["device_id"]), secrets.token_bytes(32)
        await self.send(ws, "challenge", nonce=base64.b64encode(nonce).decode())
        proof = await self.receive(ws)
        signature = base64.b64decode(proof["signature"], validate=True)
        public = self.store.active_key(device_id)
        if not public or not security.verify(public, signature, nonce):
            await self.send(ws, "error", reason="nao_autorizado")
            return None
        return device_id

    async def session(self, ws, device_id):
        old = self.online.get(device_id)
        self.online[device_id] = ws
        if old:
            await old.close()
        await self.send(ws, "welcome", epoch=self.epoch)
        log.info("Conectado: %s", device_id)
        while True:
            msg = await self.receive(ws)  # silêncio além do timeout encerra
            if not self.store.active_key(device_id):
                await ws.close(4003, "revogado")
                return
            if msg["type"] == "heartbeat":
                await self.send(ws, "heartbeat_ack", epoch=self.epoch)
            else:
                await self.send(ws, "error", reason="tipo_desconhecido")
