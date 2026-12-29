# 🂡 camera-poker — jogue pôquer físico contra o Claude, pelos olhos de uma câmera IP

> Uma câmera IP barata, um baralho de verdade e uma IA que olha a mesa, decide as
> jogadas, controla fichas, pote e blinds — e ainda provoca. Você dá as cartas; o
> Claude enxerga pela câmera e joga para ganhar.

🇧🇷 Português · [🇺🇸 English](README.en.md)

<!--
  ╔══════════════════════════════════════════════════════════════╗
  ║  📹 ESPAÇO PARA O GIF / VÍDEO DA PARTIDA (ainda vou gravar)   ║
  ║  Coloque o arquivo em docs/ e troque a linha abaixo.          ║
  ╚══════════════════════════════════════════════════════════════╝
-->
<p align="center"><em>🎬 Demo em vídeo em breve.</em></p>

---

## Como funciona

Você mostra uma carta para a câmera. A imagem vira um pedido na **ponte**, o Claude
lê, decide e te diz a jogada — aí você move as fichas na mesa física.

```mermaid
flowchart LR
    H["🧑 Humano<br/>mostra a carta"] --> C["📷 Câmera IP<br/>(foto / PTZ)"]
    C --> P["🌉 Ponte<br/>(pedidos/respostas JSON)"]
    P --> AI["🤖 Claude<br/>lê e decide"]
    AI --> D["💬 Decisão<br/>(ação, fichas, pote)"]
    D --> H2["🧑 Humano<br/>move as fichas"]
```

- **`camera.py`** — fala com a câmera pelo protocolo nativo DVRIP/Sofia (porta 34567):
  tira foto, move (PTZ), salva/vai para presets e até fala pelo alto-falante.
- **`ponte.py`** — lê pedidos JSON em `ponte/pedidos/`, executa na câmera e devolve a
  resposta em `ponte/respostas/` (e as fotos em `ponte/fotos/`). **Não abre porta de
  rede** e se encerra sozinha depois de 4 horas.

---

## A primeira partida 🃏

Na noite de **28 para 29/12/2026** rolou o jogo inaugural: heads-up, 1450 fichas para
cada um, blinds 10/20. Deu **Iceman 2900 × 0 Claude** em **27 mãos**. A IA provocou
bastante, mas na mão final foi **Ás-Rei contra Rei-Dama**, all-in no *turn*, mesa
**5 K 8 4 7**: os dois formaram par de reis, e o **Ás** do Iceman ganhou da **Dama** do Claude.

**Placar oficial: Iceman 1 × 0 Claude.** Detalhes em [PLACAR.md](PLACAR.md).

---

## Instalação (do zero até a primeira foto)

Testado no **Windows 10** com **Python 3**. Linux/macOS devem funcionar para foto e PTZ
(o recurso de *falar* usa a voz do Windows).

1. **Python 3** instalado (`python --version`).
2. **ffmpeg** no `PATH` — é requisito externo (decodifica o vídeo H.265/H.264 da câmera):
   - Windows: `choco install ffmpeg` (ou baixe em <https://ffmpeg.org> e ponha no PATH)
   - Ubuntu/Debian: `sudo apt install ffmpeg`
   - macOS: `brew install ffmpeg`

   Confira: `ffmpeg -version`
3. **Sem dependências pip** — o código usa só a biblioteca padrão do Python.
   (Se quiser isolar, crie uma venv: `python -m venv .venv`.)
4. **Configure as credenciais**: copie `.env.example` para `.env` e preencha com o IP,
   usuário e senha **da sua** câmera:
   ```
   CAM_HOST=192.168.0.10
   CAM_PORT=34567
   CAM_USER=admin
   CAM_PASS=sua-senha
   ```
5. **Primeira foto**:
   ```
   python camera.py foto
   ```
   A imagem aparece em `fotos/`. 🎉

### Mais comandos
```
python camera.py mover direita 1.0     # move 1s para a direita e para
python camera.py salvar 1              # grava a posicao atual como preset 1
python camera.py ir 1                  # vai para o preset 1
python camera.py falar "boa noite"     # fala pelo alto-falante (Windows)
```

### Jogar
1. Salve os presets da câmera: **1 = mesa**, **2 = cartas do Claude**, **3 = pote**.
2. Ligue a ponte: dê dois cliques em **`iniciar_ponte.bat`** (Windows) ou rode
   `python ponte.py`. Deixe a janela aberta.
3. **Uma conversa comum no site não basta.** Para jogar, o Claude precisa **ler e gravar
   arquivos nesta pasta** (os pedidos da ponte) e **abrir as imagens** de `ponte/fotos/`.
   Há dois caminhos:
   - **Claude Code** aberto nesta pasta; ou
   - **app Claude Desktop** com esta pasta **conectada** (acesso aos arquivos).

   A primeira partida foi jogada no **app Claude Desktop com a pasta conectada**. O caminho
   pelo **Claude Code ainda não foi testado numa partida**.
4. Cole o prompt de [JOGADOR.md](JOGADOR.md) e dê as cartas. Divirta-se.

---

## Formato dos pedidos da ponte

Cada pedido é um arquivo `.json` colocado em `ponte/pedidos/` (o nome do arquivo é o seu
identificador). A resposta sai em `ponte/respostas/<mesmo-nome>.json`. Ações aceitas:

| Pedido | Exemplo | Resposta |
|--------|---------|----------|
| Testar a ponte | `{"acao":"ping"}` | `{"ok": true}` |
| Tirar foto | `{"acao":"foto"}` | `{"ok": true, "foto": "<id>.jpg"}` |
| Ir para preset | `{"acao":"ir","n":1}` | `{"ok": true, "camera": ...}` |
| Salvar preset | `{"acao":"salvar","n":1}` | `{"ok": true, "camera": ...}` |
| Mover | `{"acao":"mover","direcao":"direita","duracao":0.5}` | `{"ok": true, "camera": ...}` |
| Esperar a cena parar | `{"acao":"esperar","segundos":30}` | `{"ok": true, "mudou": true, "foto": "<id>.jpg"}` |
| Falar | `{"acao":"falar","texto":"sua vez"}` | `{"ok": true}` |
| Apagar foto | `{"acao":"apagar_foto","foto":"x.jpg"}` | `{"ok": true}` |

Limites de segurança na ponte: `mover` ≤ 3s, `esperar` ≤ 150s, `falar` ≤ 400 caracteres.

---

## Câmeras compatíveis

O que vale **não é a marca na caixa**, e sim o protocolo **DVRIP/Sofia** na porta
**34567** — e isso muda com o firmware.

### ✅ Testada
- **Aitek** (Xiongmai, app **iCSee**), firmware **IPC_GK7201V300_G2-WR-V_S38**.
  Foto, movimento, presets e fala.

### 🟡 Podem funcionar (não testadas)
- Câmeras Wi-Fi **com motor** que usam o app **iCSee** ou **XMEye** e têm a **porta 34567**
  aberta na rede local.
- **Gravadores DVR/NVR de base Xiongmai.** Há relatos dessa porta em aparelhos **SANNCE**,
  **H.View** e em alguns **Annke** e **Q-See** antigos
  ([referência](https://internet-security.com/ports/port-34567-TCP.html)). Atenção: são
  **gravadores**, não a câmera em si, e podem **não ter PTZ nem fala**.

> A marca na caixa **não garante nada**. O que vale é o protocolo DVRIP/Sofia, e ele muda
> conforme o firmware.

### ❌ Não funcionam hoje
- Câmeras que só oferecem **RTSP/ONVIF** ou que só funcionam pela **nuvem do fabricante**.
  O projeto ainda não fala esses protocolos.

### 🔎 Como descobrir se a tua serve
1. Veja se o app dela é o **iCSee** ou o **XMEye**.
2. Descubra o **IP** dela no app ou no roteador.
3. No PowerShell: `Test-NetConnection IP_DA_CAMERA -Port 34567`
4. Se der `TcpTestSucceeded: True`, preencha o `.env` e rode: `python camera.py foto`

Teste **só câmera própria** e **não insista** se a senha for recusada (a conta pode travar).

### 📷 Preciso de motor?
O prompt do [JOGADOR.md](JOGADOR.md) usa **3 posições salvas**, então o ideal é uma câmera
**com motor (PTZ)**. Uma câmera fixa que enxergue tudo exigiria adaptar o prompt — e isso
**não foi testado**.

### 🙋 Testou a tua?
Abra uma [issue de câmera testada](https://github.com/mariovagner10/claude-plays-poker/issues/new?template=camera-testada.md)
contando **marca, modelo, firmware** e o que funcionou. **Não poste senha, IP nem foto de
casa.**

### 💡 Dica técnica de PTZ (pode poupar horas)
No firmware testado, um comando de **movimento** só funciona com **`"Preset": 65535`**
(a sentinela do FunSDK/app). Com `-1` ou `0` a câmera responde `Ret=100` mas **não se
move**. Para **parar**, reenvie o mesmo comando com **`"Preset": -1`**. O movimento é
contínuo até o stop — por isso `mover()` recebe uma duração (inicia, espera, para).

---

## Segurança

- Use **só na sua rede local** e com uma **câmera sua**.
- **Não abra a porta da câmera na internet.** Exponha-a só na LAN.
- **Troque a senha de fábrica** da câmera.
- **Não insista em login errado**: muitas dessas câmeras **travam a conta** depois de
  tentativas repetidas. A ponte já para sozinha ao receber recusa de login, de propósito.
- Credenciais ficam **só no `.env`**, que **nunca** vai para o git.

---

## Créditos

O protocolo DVRIP/Sofia foi implementado do zero neste projeto. O entendimento do
protocolo (formato dos pacotes, IDs de mensagem e o hash de senha "sofia") teve como
referência o projeto **[python-dvr](https://github.com/NeiroNx/python-dvr)**, ao qual
fica o agradecimento. O `sofia_hash` segue o algoritmo canônico de interoperabilidade do
Xiongmai. A versão mantida pela **[OpenIPC](https://github.com/OpenIPC/python-dvr)** está
sob licença **MIT**.

## Aviso

Projeto **por diversão**. **Sem dinheiro real.** Sem qualquer vínculo com a **Anthropic**
nem com o fabricante da câmera. Marcas e nomes citados pertencem aos seus donos.

---

## Próximos passos

- Mais jogadores na mesa (não só heads-up).
- Suporte a câmeras RTSP/ONVIF.
- Vídeo da revanche no YouTube.

**Placar atual: Iceman 1 × 0 Claude.** A revanche vem. 😏
