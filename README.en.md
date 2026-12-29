# 🂡 camera-poker — play physical poker against Claude, through the eyes of an IP camera

> A cheap IP camera, a real deck of cards, and an AI that watches the table, makes the
> plays, tracks chips, pot and blinds — and talks trash. You deal the cards; Claude sees
> through the camera and plays to win.

[🇧🇷 Português](README.md) · 🇺🇸 English

<!--
  ╔══════════════════════════════════════════════════════════════╗
  ║  📹 SPACE FOR THE MATCH GIF / VIDEO (to be recorded)         ║
  ║  Drop the file in docs/ and replace the line below.           ║
  ╚══════════════════════════════════════════════════════════════╝
-->
<p align="center"><em>🎬 Video demo coming soon.</em></p>

---

## How it works

You show a card to the camera. The image becomes a request on the **bridge**, Claude
reads it, decides, and tells you the play — then you move the chips on the physical table.

```mermaid
flowchart LR
    H["🧑 Human<br/>shows the card"] --> C["📷 IP camera<br/>(photo / PTZ)"]
    C --> P["🌉 Bridge<br/>(JSON requests/replies)"]
    P --> AI["🤖 Claude<br/>reads and decides"]
    AI --> D["💬 Decision<br/>(action, chips, pot)"]
    D --> H2["🧑 Human<br/>moves the chips"]
```

- **`camera.py`** — talks to the camera over the native DVRIP/Sofia protocol (port 34567):
  takes photos, moves (PTZ), saves/recalls presets, and even speaks through the speaker.
- **`ponte.py`** (the bridge) — reads JSON requests from `ponte/pedidos/`, runs them on
  the camera and writes replies to `ponte/respostas/` (photos in `ponte/fotos/`). It
  **opens no network port** and shuts itself down after 4 hours.

---

## The first match 🃏

On the night of **Dec 28 → 29, 2026** we played the inaugural game: heads-up, 1450 chips
each, blinds 10/20. Final score: **Iceman 2900 × 0 Claude** in **27 hands**. The AI talked
plenty of trash, but on the final hand it was **Ace-King against King-Queen**, all-in on
the turn, board **5 K 8 4 7**: both made a pair of kings, and Iceman's **Ace** beat
Claude's **Queen**.

**Official score: Iceman 1 × 0 Claude.** Details in [PLACAR.md](PLACAR.md).

---

## Install (from zero to your first photo)

Tested on **Windows 10** with **Python 3**. Linux/macOS should work for photos and PTZ
(the *speak* feature uses the Windows voice).

1. **Python 3** installed (`python --version`).
2. **ffmpeg** on your `PATH` — an external requirement (it decodes the camera's H.265/H.264
   video):
   - Windows: `choco install ffmpeg` (or download from <https://ffmpeg.org> and add to PATH)
   - Ubuntu/Debian: `sudo apt install ffmpeg`
   - macOS: `brew install ffmpeg`

   Check: `ffmpeg -version`
3. **No pip dependencies** — the code uses only the Python standard library.
   (To isolate it, create a venv: `python -m venv .venv`.)
4. **Set the credentials**: copy `.env.example` to `.env` and fill in **your** camera's
   IP, user and password:
   ```
   CAM_HOST=192.168.0.10
   CAM_PORT=34567
   CAM_USER=admin
   CAM_PASS=your-password
   ```
5. **First photo**:
   ```
   python camera.py foto
   ```
   The image lands in `fotos/`. 🎉

### More commands
```
python camera.py mover direita 1.0     # move right for 1s and stop
python camera.py salvar 1              # save current position as preset 1
python camera.py ir 1                  # go to preset 1
python camera.py falar "good evening"  # speak through the speaker (Windows)
```

### Playing
1. Save the camera presets: **1 = table**, **2 = Claude's cards**, **3 = pot**.
2. Start the bridge: double-click **`iniciar_ponte.bat`** (Windows) or run
   `python ponte.py`. Leave the window open.
3. **A plain chat on the website is not enough.** To play, Claude must **read and write
   files in this folder** (the bridge requests) and **open the images** in `ponte/fotos/`.
   Two ways:
   - **Claude Code** open in this folder; or
   - the **Claude Desktop app** with this folder **connected** (file access).

   The first match was played in the **Claude Desktop app with the folder connected**. The
   **Claude Code** path **has not been tested in a match yet**.
4. Paste the prompt from [JOGADOR.md](JOGADOR.md) (Portuguese) and deal the cards. Enjoy.

---

## Bridge request format

Each request is a `.json` file dropped into `ponte/pedidos/` (the file name is your id).
The reply shows up in `ponte/respostas/<same-name>.json`. Accepted actions:

| Request | Example | Reply |
|---------|---------|-------|
| Ping the bridge | `{"acao":"ping"}` | `{"ok": true}` |
| Take a photo | `{"acao":"foto"}` | `{"ok": true, "foto": "<id>.jpg"}` |
| Go to preset | `{"acao":"ir","n":1}` | `{"ok": true, "camera": ...}` |
| Save preset | `{"acao":"salvar","n":1}` | `{"ok": true, "camera": ...}` |
| Move | `{"acao":"mover","direcao":"direita","duracao":0.5}` | `{"ok": true, "camera": ...}` |
| Wait for the scene to settle | `{"acao":"esperar","segundos":30}` | `{"ok": true, "mudou": true, "foto": "<id>.jpg"}` |
| Speak | `{"acao":"falar","texto":"your turn"}` | `{"ok": true}` |
| Delete a photo | `{"acao":"apagar_foto","foto":"x.jpg"}` | `{"ok": true}` |

Direction values are in Portuguese: `cima`, `baixo`, `esquerda`, `direita` (and diagonals).
Bridge safety limits: `mover` ≤ 3s, `esperar` ≤ 150s, `falar` ≤ 400 chars.

---

## Compatible cameras

What matters is **not the brand on the box**, but the **DVRIP/Sofia** protocol on port
**34567** — and that changes with the firmware.

### ✅ Tested
- **Aitek** (Xiongmai, **iCSee** app), firmware **IPC_GK7201V300_G2-WR-V_S38**.
  Photo, movement, presets and speech.

### 🟡 May work (untested)
- Wi-Fi cameras **with a motor** that use the **iCSee** or **XMEye** app and have **port
  34567** open on the local network.
- **Xiongmai-based DVR/NVR recorders.** This port has been reported on **SANNCE**,
  **H.View** and some older **Annke** and **Q-See** units
  ([reference](https://internet-security.com/ports/port-34567-TCP.html)). Note: these are
  **recorders**, not the camera itself, and may have **no PTZ or speech**.

> The brand on the box **guarantees nothing**. What matters is the DVRIP/Sofia protocol,
> and it changes with the firmware.

### ❌ Not working today
- Cameras that only offer **RTSP/ONVIF** or that only work through the **manufacturer's
  cloud**. The project doesn't speak those protocols yet.

### 🔎 How to tell if yours works
1. Check whether its app is **iCSee** or **XMEye**.
2. Find its **IP** in the app or your router.
3. In PowerShell: `Test-NetConnection CAMERA_IP -Port 34567`
4. If you get `TcpTestSucceeded: True`, fill in `.env` and run: `python camera.py foto`

Test **only your own camera**, and **don't retry** if the password is rejected (the account
may lock).

### 📷 Do I need a motor?
The [JOGADOR.md](JOGADOR.md) prompt uses **3 saved positions**, so ideally you want a camera
**with a motor (PTZ)**. A fixed camera that sees everything would require adapting the
prompt — and that **hasn't been tested**.

### 🙋 Tested yours?
Open a [camera-tested issue](https://github.com/mariovagner10/claude-plays-poker/issues/new?template=camera-testada.md)
with the **brand, model, firmware** and what worked. **Don't post passwords, IPs or photos
of your home.**

### 💡 PTZ tip (may save you hours)
On the tested firmware, a **movement** command only works with **`"Preset": 65535`** (the
FunSDK/app sentinel). With `-1` or `0` the camera answers `Ret=100` but **does not move**.
To **stop**, resend the same command with **`"Preset": -1`**. Movement is continuous until
the stop — that's why `mover()` takes a duration (start, wait, stop).

---

## Security

- Use it **only on your local network**, with a **camera you own**.
- **Do not expose the camera's port to the internet.** Keep it on the LAN.
- **Change the factory password.**
- **Don't hammer a wrong login**: many of these cameras **lock the account** after
  repeated attempts. The bridge deliberately stops on a login rejection.
- Credentials live **only in `.env`**, which **never** goes to git.

---

## Credits

The DVRIP/Sofia protocol was implemented from scratch in this project. Understanding the
protocol (packet format, message IDs and the "sofia" password hash) was informed by the
**[python-dvr](https://github.com/NeiroNx/python-dvr)** project, which is gratefully
acknowledged. `sofia_hash` follows Xiongmai's canonical interoperability algorithm. The
version maintained by **[OpenIPC](https://github.com/OpenIPC/python-dvr)** is licensed
under **MIT**.

## Disclaimer

A **for-fun** project. **No real money.** Not affiliated with **Anthropic** or with the
camera manufacturer. Trademarks and names belong to their owners.

---

## Roadmap

- More players at the table (beyond heads-up).
- RTSP/ONVIF camera support.
- A rematch video on YouTube.

**Current score: Iceman 1 × 0 Claude.** The rematch is coming. 😏
