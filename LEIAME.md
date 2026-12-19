# JARVIS: servidor, assistente e memória

- `cpp/`: servidor em C++20 (Boost.Beast, OpenSSL, SQLite)
- `server/`: versão em Python e cliente simulado (mesmo protocolo)

## Aplicativo do celular (APK)
O celular usa o **mesmo cérebro em C++** do servidor (pasta `cpp/src`), compilado pelo NDK do Android. Só a casca fica em Kotlin, porque microfone, voz e permissões do Android só são acessíveis assim.

**Gerar o APK pelo GitHub**
1. Crie um repositório no GitHub e envie o conteúdo desta pasta (`.github`, `android`, `cpp`, `server`, `core_test`).
2. Se o envio pelo navegador ignorar a pasta oculta `.github`, crie o arquivo pelo site: *Add file → Create new file*, nome `.github/workflows/android.yml`, e cole o conteúdo do arquivo de mesmo nome deste pacote.
3. Abra a aba **Actions → Gerar APK do JARVIS → Run workflow**. Leva alguns minutos.
4. Ao terminar, baixe o artefato **jarvis-apk**, descompacte e passe `app-debug.apk` ao celular.
5. No celular, permita instalar de fontes desconhecidas e abra o APK.
Se a compilação falhar, copie a mensagem de erro do Actions e me envie.

**Parear**
1. No PC: `jarvis serve` (e libere a porta 8765 no firewall, comando acima). Em outro terminal: `jarvis code`.
2. No app: endereço `IP_DO_PC:8765`, a impressão digital e o código mostrados. A impressão tem 64 caracteres: envie-a para o celular por mensagem e cole.
3. Toque em **Parear**. O status passa a mostrar "Principal · computador conectado".

**Como funciona**
- Com o PC conectado, os pedidos vão para ele. Se ele cair (sem sinal por 10 s) ou desligar, o celular assume com o cérebro local. Isso inclui memória, fatos, regras e o que você ensinou. Quando o PC volta, a conexão é retomada sozinha.
- O celular fala as respostas (voz do Android) e ouve pelo botão **Falar** (reconhecimento do Google; precisa estar instalado).
- **Bateria** abre o ajuste que impede o Android de encerrar o app.

**Ainda não existe no app:** palavra de ativação ("Jarvis?"), pareamento por QR code, controle de dispositivos da casa, sincronização de memória com o PC, e pesquisa na web pelo celular (ela é feita pelo servidor). O K41S é de 32 bits, então o app inclui as duas arquiteturas (armeabi-v7a e arm64-v8a).

## Compilar no Windows
Requer Visual Studio 2022 (desenvolvimento para desktop com C++), Git e vcpkg.
No PowerShell do desenvolvedor:

    git clone https://github.com/microsoft/vcpkg C:\vcpkg
    C:\vcpkg\bootstrap-vcpkg.bat
    cd cpp
    cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=C:\vcpkg\scripts\buildsystems\vcpkg.cmake
    cmake --build build --config Release

A primeira compilação demora, pois o vcpkg baixa e compila as bibliotecas.

## Usar
    .\build\Release\jarvis.exe serve      (deixe este terminal aberto)
    .\build\Release\jarvis.exe code       (em outro: impressão digital e código)

Cliente simulado (Python 3.12), na pasta `server`:

    pip install -r requirements.txt
    python -m jarvis sim-pair wss://127.0.0.1:8765 IMPRESSAO CODIGO
    python -m jarvis sim-run

Para outro aparelho na rede, use o IP do PC e libere a porta (PowerShell como administrador):

    New-NetFirewallRule -DisplayName "JARVIS" -Direction Inbound -Protocol TCP -LocalPort 8765 -Action Allow -Profile Private

## Conversar
    .\build\Release\jarvis.exe chat

O primeiro uso cria `config.json` em `%LOCALAPPDATA%\JarvisCpp`. Edite-o:

    {
      "llm": {"enabled": true, "host": "127.0.0.1", "port": 11434, "model": "NOME_NO_OLLAMA"},
      "allowed_folders": ["C:\\Users\\VOCE\\Documents"],
      "apps": {"spotify": {"open": "spotify:", "process": "Spotify.exe"}}
    }

- Sem `llm`, o JARVIS entende só frases conhecidas (modo do celular).
- Só pastas e programas listados aqui podem ser usados. Fechar programas e apagar ou corrigir memórias pedem confirmação.
- Instale o Ollama, baixe um modelo e coloque o nome dele em `model`.

## Pesquisa antes de responder
Perguntas gerais ("quem descobriu o Brasil?", "qual a altura do Everest?") e pedidos como "pesquise sobre X" passam por uma pesquisa antes da resposta. Com o Ollama ligado, ele responde citando as fontes [1], [2]. Sem ele, mostra o que encontrou e os links.

No `config.json`:

    "web": {"enabled": true, "provider": "wikipedia", "lang": "pt", "max_results": 4}

- `wikipedia`: gratuita, sem cadastro, boa para fatos e conceitos.
- `searxng`: busca geral na web. Você hospeda o SearXNG (código aberto, por exemplo com Docker), ativa o formato `json` nas configurações dele e usa `"provider": "searxng", "searxng_url": "http://127.0.0.1:8080"`.
- Se o config.json já existia antes desta versão, acrescente o bloco `web`. Sem ele a pesquisa fica desligada.

Privacidade: só o texto da pergunta vai ao serviço de busca. Memórias nunca são enviadas. Perguntas sobre o que você contou ("qual o nome do meu cachorro?") são respondidas só pela memória. Comandos e conversa ("como você está?") não pesquisam.
Segurança: o texto das páginas é tratado como dado. A chamada ao modelo que lê os resultados não recebe ferramentas, então uma página não consegue mandar o JARVIS executar nada.
No Windows os certificados do sistema são usados automaticamente. Se a compilação reclamar disso, use `-DJARVIS_WIN_CA=OFF` e aponte `"ca_file"` para um arquivo `cacert.pem`.

## Aprender só de você falar
Com `"auto_learn": true` (padrão), frases comuns viram memória sem você pedir: "meu cachorro se chama Rex", "eu moro em Aparecida", "eu gosto de café". Ele responde "Anotei: ..." e `errado` desfaz.
Não guarda estados passageiros ("estou com sono", "meu pc está lento"), perguntas, nem dados sensíveis (senha, CPF, cartão, token, números longos). Para guardar algo assim mesmo, peça: "lembre que ...".

## Como o JARVIS aprende com você
Há um modelo próprio (Naive Bayes), treinado do zero no seu computador. Ele não vem de nenhum modelo pronto.

- **Aprende usando:** cada pedido que dá certo (por regra ou pelo Ollama) vira um exemplo. Depois de 3 usos parecidos, o JARVIS passa a entender variações da frase sozinho.
- **Ensino direto:** `ensine: ligue o som => apps_open spotify` vale como 3 usos.
- **Correção:** diga `errado` logo após uma resposta. Se foi um palpite dele, a frase deixa de ser adivinhada; se ele aprendeu errado, o exemplo é apagado.
- **Segurança:** ações de nível 2 (fechar programas, apagar ou corrigir memória) continuam pedindo confirmação, mesmo quando aprendidas.
- O Ollama é opcional: ele atua como professor, e o modelo próprio assume o que já aprendeu sem chamá-lo.

Limites: o modelo próprio escolhe ações e valores, não conversa. Só aprende ações com no máximo um valor, e a lista de exemplos ainda não tem limite de tamanho.

## Testes (rodados no Linux)
    python test_assistant.py build\Release\jarvis.exe
    python test_chat.py build\Release\jarvis.exe
    python test_learning.py build\Release\jarvis.exe
    python test_research.py build\Release\jarvis.exe
    python test_cpp.py build\Release\jarvis.exe     (na pasta cpp)
    python -m pytest                                (na pasta server)

## Testar o cérebro do celular no computador
    cd core_test
    cmake -S . -B build && cmake --build build
    ./build/test_core

## Ainda não existe
Descoberta automática (mDNS), voz, app Android, Home Assistant, interface visual, sincronização de memória e organização de arquivos.
