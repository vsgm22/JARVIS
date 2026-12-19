"""Testa pesquisa antes de responder e aprendizado por frase comum. Uso: python test_research.py BINARIO"""
import asyncio, datetime, ipaddress, json, os, sqlite3, ssl, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
from jarvis import client
import mock_ollama

binary = str(Path(sys.argv[1]).resolve())
URL = "wss://127.0.0.1:18772"
WIKI = {"query": {"pages": [
    {"pageid": 2, "title": "Pedro Álvares Cabral", "index": 2, "extract": "Navegador português."},
    {"pageid": 1, "title": "Descobrimento do Brasil", "index": 1,
     "extract": "O descobrimento do Brasil ocorreu em 22 de abril de 1500, quando a frota de Cabral chegou à Bahia."}]}}
SEARX = {"results": [{"title": "Monte Everest", "content": "Tem <b>8.849</b> metros de altura.", "url": "https://exemplo.org/everest"}]}

def make_cert(folder):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "mock")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), True).sign(key, hashes.SHA256()))
    (folder / "mock.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (folder / "mock.key").write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return folder / "mock.pem", folder / "mock.key"

def web_mock(tls_folder=None):
    log = []
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urlparse(self.path)
            log.append({"path": u.path, "q": parse_qs(u.query), "ua": self.headers.get("User-Agent", "")})
            body = json.dumps(SEARX if u.path == "/search" else WIKI).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)
        def log_message(self, *a): pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    if tls_folder:
        cert, key = make_cert(tls_folder)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(cert, key)
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port, log

def setup(web=None, llm=None):
    home = Path(tempfile.mkdtemp())
    cfg = {"llm": llm or {"enabled": False}, "web": web or {"enabled": False}, "allowed_folders": [], "apps": {}}
    (home / "config.json").write_text(json.dumps(cfg))
    return home, {**os.environ, "JARVIS_HOME": str(home)}

def start(env):
    p = subprocess.Popen([binary, "serve", "18772"], env=env, stdout=subprocess.PIPE, text=True)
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

class Conn:
    def __init__(self, env): self.env = env
    async def __aenter__(self):
        out = subprocess.run([binary, "code"], env=self.env, capture_output=True, text=True, check=True).stdout.splitlines()
        self.ident = await client.pair(URL, out[0].split()[-1], out[1].split()[-1], "teste")
        self.ctx = client.pinned(URL, self.ident["fingerprint"])
        self.ws = await self.ctx.__aenter__()
        await client.login(self.ws, self.ident)
        return self.ws
    async def __aexit__(self, *a): await self.ctx.__aexit__(*a)

def run(env, scenario):
    server = start(env)
    try:
        asyncio.run(scenario())
    finally:
        stop(server)

def learning_by_telling():
    home, env = setup()
    async def main():
        async with Conn(env) as ws:
            expect(await say(ws, "Meu cachorro se chama Rex"), "Anotei", "memoria")
            expect(await say(ws, "Eu moro em Aparecida de Goiânia"), "Anotei")
            expect(await say(ws, "Eu moro em Aparecida de Goiânia"), "Já sabia")
            expect(await say(ws, "Minha senha do banco é 1234"), "sensível")
            expect(await say(ws, "Estou com sono"), "Não entendi")
            expect(await say(ws, "Meu pc está lento"), "Não entendi")
            expect(await say(ws, "Qual o nome do meu cachorro?"), "Rex", "memoria")
            expect(await say(ws, "Onde eu moro?"), "Aparecida")
            expect(await say(ws, "Qual o nome do meu gato?"), "Ainda não sei")
            expect(await say(ws, "Eu gosto de café sem açúcar"), "Anotei")
            expect(await say(ws, "errado"), "apaguei")
            expect(await say(ws, "O que eu gosto?"), "Ainda não sei")
        rows = [r[0] for r in sqlite3.connect(home / "jarvis.db").execute("SELECT text FROM memories")]
        assert rows == ["Meu cachorro se chama Rex", "Eu moro em Aparecida de Goiânia"], rows
        print("OK aprende só de ouvir, ignora dado sensível e estado passageiro, responde pela memória e aceita 'errado'")
    run(env, main)
    async def again():
        async with Conn(env) as ws:
            expect(await say(ws, "Qual o nome do meu cachorro?"), "Rex", "memoria")
        print("OK o que foi dito persiste após reiniciar")
    run(env, again)

def research_with_llm():
    folder = Path(tempfile.mkdtemp())
    wport, wlog = web_mock(folder)
    port, seen = mock_ollama.start({}, hook=lambda m: {"role": "assistant", "content": "ECO " + m[-1]["content"]}
                                   if m[-1]["role"] == "user" and m[-1]["content"].startswith("Pergunta:") else None)
    home, env = setup({"enabled": True, "provider": "wikipedia", "wikipedia_url": f"https://127.0.0.1:{wport}",
                       "ca_file": str(folder / "mock.pem")}, {"enabled": True, "port": port, "model": "teste"})
    async def main():
        async with Conn(env) as ws:
            expect(await say(ws, "Meu cachorro se chama Rex"), "Anotei")
            r = await say(ws, "Quem descobriu o Brasil?")
            expect(r, "Fontes pesquisadas agora", "pesquisa")
            expect(r, "22 de abril de 1500")
            assert r["sources"][0]["url"] == f"https://127.0.0.1:{wport}/wiki/Descobrimento_do_Brasil", r["sources"]
            assert len(wlog) == 1 and wlog[0]["q"]["gsrsearch"] == ["descobriu Brasil"], wlog     # palavras-chave, não a frase
            assert "Jarvis" in wlog[0]["ua"], wlog
            r = await say(ws, "Qual o nome do meu cachorro?")
            expect(r, "Rex"); assert "Fontes pesquisadas" not in r["text"]
            assert len(wlog) == 1, "pergunta pessoal não pode ir para a internet"
            r = await say(ws, "Pesquise sobre Machado de Assis")
            expect(r, "Fontes pesquisadas agora")
            assert len(wlog) == 2 and "Machado" in wlog[1]["q"]["gsrsearch"][0], wlog
            await say(ws, "Quanta RAM está em uso?")
            await say(ws, "Como você está?")
            assert len(wlog) == 2, "comandos e conversa não devem pesquisar"
        print("OK pesquisa antes de responder (HTTPS verificado), só palavras-chave, memória junto, pessoais e comandos ficam de fora")
    run(env, main)

def research_without_llm():
    folder = Path(tempfile.mkdtemp())
    wport, wlog = web_mock(folder)
    home, env = setup({"enabled": True, "provider": "wikipedia", "wikipedia_url": f"https://127.0.0.1:{wport}",
                       "ca_file": str(folder / "mock.pem")})
    async def main():
        async with Conn(env) as ws:
            r = await say(ws, "Quem descobriu o Brasil?")
            expect(r, "Pesquisei"); expect(r, "Descobrimento do Brasil"); expect(r, "1500")
        print("OK sem IA, mostra o que encontrou com as fontes")
    run(env, main)
    home, env = setup({"enabled": True, "provider": "wikipedia", "wikipedia_url": f"https://127.0.0.1:{wport}"})  # sem ca_file
    before = len(wlog)
    async def untrusted():
        async with Conn(env) as ws:
            expect(await say(ws, "Quem descobriu o Brasil?"), "sem pesquisa")
        assert len(wlog) == before, "certificado não confiável não pode ser aceito"
        print("OK certificado não confiável é recusado")
    run(env, untrusted)

def searxng():
    port, log = web_mock()
    home, env = setup({"enabled": True, "provider": "searxng", "searxng_url": f"http://127.0.0.1:{port}"})
    async def main():
        async with Conn(env) as ws:
            r = await say(ws, "Qual a altura do Everest?")
            expect(r, "Monte Everest"); expect(r, "8.849 metros"); assert "<b>" not in r["text"]
        assert log[0]["q"]["q"] == ["Qual a altura do Everest?"] and log[0]["q"]["format"] == ["json"], log
        print("OK SearXNG")
    run(env, main)

learning_by_telling()
research_with_llm()
research_without_llm()
searxng()
