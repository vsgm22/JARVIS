"""Cliente simulado. Faz o papel do K41S até o app Android existir."""
import asyncio, base64, hashlib, json, ssl
from contextlib import asynccontextmanager
from websockets.asyncio.client import connect
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

@asynccontextmanager
async def pinned(url, fingerprint):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # a confiança vem da impressão digital abaixo
    async with connect(url, ssl=ctx, open_timeout=5) as ws:
        der = ws.transport.get_extra_info("ssl_object").getpeercert(binary_form=True)
        if hashlib.sha256(der).hexdigest() != fingerprint.lower():
            raise ConnectionError("certificado diferente do esperado")
        yield ws

async def request(ws, type_, timeout=10, **data):
    await ws.send(json.dumps({"v": 1, "type": type_, **data}))
    reply = json.loads(await asyncio.wait_for(ws.recv(), timeout))
    if reply["type"] == "error":
        raise PermissionError(reply["reason"])
    return reply

async def pair(url, fingerprint, code, name):
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(serialization.Encoding.PEM,
             serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    private = key.private_bytes(serialization.Encoding.PEM,
              serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    async with pinned(url, fingerprint) as ws:
        reply = await request(ws, "pair", code=code, name=name, public_key=public)
    return {"url": url, "fingerprint": fingerprint,
            "device_id": reply["device_id"], "private_key": private}

async def login(ws, identity):
    challenge = await request(ws, "hello", device_id=identity["device_id"])
    key = serialization.load_pem_private_key(identity["private_key"].encode(), None)
    signature = key.sign(base64.b64decode(challenge["nonce"]), ec.ECDSA(hashes.SHA256()))
    return await request(ws, "auth", signature=base64.b64encode(signature).decode())
