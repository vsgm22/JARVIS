"""Ollama simulado para testes: responde com chamadas de ferramenta roteirizadas."""
import json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

def start(script, hook=None):
    """script: {texto do usuário: (ferramenta, argumentos)}. Devolve (porta, requisições vistas)."""
    seen = []
    def rules(messages):
        if hook and hook(messages):
            return hook(messages)
        last = messages[-1]
        if last["role"] == "tool":
            return {"role": "assistant", "content": "Resultado: " + last["content"]}
        if last["content"] in script:
            name, args = script[last["content"]]
            return {"role": "assistant", "content": "",
                    "tool_calls": [{"function": {"name": name, "arguments": args}}]}
        return {"role": "assistant", "content": "Olá"}
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(req)
            body = json.dumps({"message": rules(req["messages"])}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port, seen
