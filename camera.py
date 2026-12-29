#!/usr/bin/env python3
"""
camera.py - controle local da camera Xiongmai/iCSee pelo protocolo nativo
DVRIP/Sofia (porta 34567). Rede local apenas.

Funcoes pedidas:
    tirar_foto(caminho=None)          -> captura um frame e salva em JPG
    mover(direcao, duracao=1.0)       -> envia comando de PTZ (ver nota abaixo)
    salvar_posicao(numero)            -> grava preset de PTZ
    ir_para_posicao(numero)           -> vai para preset de PTZ

Credenciais ficam no arquivo .env (mesma pasta), FORA do git.
Requisito externo: ffmpeg no PATH (para decodificar o stream H.265/H.264).

NOTA sobre PTZ (IPC_GK7201V300_G2-WR-V_S38):
    A camera TEM motor pan/tilt e se move. O pulo do gato: um comando de
    MOVIMENTO usa "Preset": 65535 (sentinela do FunSDK/app). Com -1 ou 0 a
    camera responde Ret=100 mas NAO se move. Para PARAR, reenvia-se o mesmo
    comando com "Preset": -1. O movimento e CONTINUO ate o stop, por isso
    mover() usa duracao (inicia, espera, para).

Este script NAO altera configuracao nem firmware da camera e NAO a expoe na
internet (fala so com o IP dela na LAN).
"""
import os
import sys
import socket
import struct
import json
import hashlib
import string
import time
import subprocess
import pathlib
import datetime

# =========================== .env (sem dependencia) ===========================

def _load_env(path=None):
    p = pathlib.Path(path or (pathlib.Path(__file__).resolve().parent / ".env"))
    cfg = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("CAM_HOST", "CAM_PORT", "CAM_USER", "CAM_PASS"):
        if os.environ.get(k):  # variavel de ambiente tem prioridade
            cfg[k] = os.environ[k]
    return cfg

# =========================== protocolo DVRIP/Sofia ============================

_HDR = struct.Struct("<BBxxIIBBHI")   # magic,ver,2pad,session,number,frag0,frag1,type,len
_MAGIC, _VERSION = 0xFF, 0x01
_CHARS = string.digits + string.ascii_uppercase + string.ascii_lowercase  # 62 chars

# message ids
_LOGIN     = 1000
_PTZ       = 1400
_MON_START = 1410   # DoMonitor (Action = Start/Stop)
_MON_CLAIM = 1413   # MonitorClaim (Action = Claim)
_MON_DATA  = 1412   # pacotes de dados de video
_TALK_CLAIM = 1434  # OPTalk Claim
_TALK_START = 1430  # OPTalk Start/Stop
_TALK_DATA  = 1432  # quadros de audio para o alto-falante

_TTS_PS1 = r'''param([string]$TextFile,[string]$OutWav,[string]$Voice="Microsoft Maria Desktop",[int]$Rate=1)
Add-Type -AssemblyName System.Speech
$t=[System.IO.File]::ReadAllText($TextFile,[System.Text.Encoding]::UTF8)
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $s.SelectVoice($Voice) } catch {}
$s.Rate=$Rate
$s.SetOutputToWaveFile($OutWav)
$s.Speak($t)
$s.Dispose()
'''


def _sofia_hash(password: str) -> str:
    m = hashlib.md5(password.encode("utf-8")).digest()
    return "".join(_CHARS[(m[i] + m[i + 1]) % 62] for i in range(0, 16, 2))


class CameraError(Exception):
    pass


class LoginError(CameraError):
    def __init__(self, ret, reply):
        self.ret, self.reply = ret, reply
        super().__init__(f"login recusado pela camera (Ret={ret}): {reply}")


class _DVRIP:
    """Camada minima de pacote/sessao do protocolo nativo Xiongmai."""

    def __init__(self, host, port=34567, timeout=6):
        self.host, self.port, self.timeout = host, port, timeout
        self.sock = None
        self.session = 0
        self.number = 0

    @property
    def sid(self):
        return "0x%08X" % self.session

    def connect(self):
        self.sock = socket.create_connection((self.host, self.port), self.timeout)
        self.sock.settimeout(self.timeout)

    def close(self):
        try:
            if self.sock:
                self.sock.close()
        finally:
            self.sock = None

    def _recvn(self, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("conexao fechada pela camera")
            buf += chunk
        return bytes(buf)

    def send(self, msgid, payload):
        body = json.dumps(payload, separators=(",", ":")).encode("ascii") + b"\x0a\x00"
        self.sock.sendall(_HDR.pack(_MAGIC, _VERSION, self.session, self.number,
                                    0, 0, msgid, len(body)) + body)
        self.number += 1

    def recv_packet(self):
        head = self._recvn(_HDR.size)
        _magic, _ver, _sess, _num, _f0, _f1, mtype, length = _HDR.unpack(head)
        payload = self._recvn(length) if length else b""
        return mtype, payload

    def recv_json(self):
        mtype, payload = self.recv_packet()
        text = payload.rstrip(b"\x00\n\\").decode("utf-8", "replace")
        try:
            return mtype, (json.loads(text) if text else {})
        except Exception:
            return mtype, {"_raw": text}

    def request(self, msgid, payload):
        self.send(msgid, payload)
        return self.recv_json()

    def login(self, user, password):
        _, reply = self.request(_LOGIN, {
            "EncryptType": "MD5", "LoginType": "DVRIP-Web",
            "UserName": user, "PassWord": _sofia_hash(password)})
        if reply.get("Ret") == 100 and "SessionID" in reply:
            self.session = int(str(reply["SessionID"]), 16)
            return reply
        raise LoginError(reply.get("Ret"), reply)

    # --- stream de video (OPMonitor) ---
    def grab_stream(self, seconds=2.5, stream="Main", channel=0, max_bytes=8_000_000):
        params = {"Channel": channel, "StreamType": stream, "TransMode": "TCP"}
        self.send(_MON_CLAIM, {"Name": "OPMonitor", "SessionID": self.sid,
                               "OPMonitor": {"Action": "Claim", "Parameter": params}})
        self.recv_json()
        self.send(_MON_START, {"Name": "OPMonitor", "SessionID": self.sid,
                               "OPMonitor": {"Action": "Start", "Parameter": params}})
        buf = bytearray()
        deadline = time.time() + seconds
        self.sock.settimeout(3)
        try:
            while time.time() < deadline and len(buf) < max_bytes:
                try:
                    mtype, payload = self.recv_packet()
                except socket.timeout:
                    break
                if mtype == _MON_DATA:
                    buf += payload
        finally:
            try:
                self.sock.settimeout(self.timeout)
                self.send(_MON_START, {"Name": "OPMonitor", "SessionID": self.sid,
                                       "OPMonitor": {"Action": "Stop", "Parameter": params}})
            except Exception:
                pass
        return bytes(buf)

    # --- audio para o alto-falante (OPTalk) ---
    def optalk(self, alaw_bytes, data_msgid=_TALK_DATA):
        fmt = {"BitRate": 128, "EncodeType": "G711_ALAW", "SampleBit": 8, "SampleRate": 8}
        self.send(_TALK_CLAIM, {"Name": "OPTalk", "SessionID": self.sid,
                                "OPTalk": {"Action": "Claim", "AudioFormat": fmt}})
        self.recv_json()
        self.send(_TALK_START, {"Name": "OPTalk", "SessionID": self.sid,
                                "OPTalk": {"Action": "Start", "AudioFormat": fmt}})
        try:
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        CH = 320  # 320 amostras A-law @ 8kHz = 40 ms
        frames = [alaw_bytes[i:i + CH] for i in range(0, len(alaw_bytes), CH)]
        if frames and 0 < len(frames[-1]) < CH:
            frames[-1] = frames[-1] + b"\xd5" * (CH - len(frames[-1]))  # silencio A-law
        t0 = time.time()
        for n, fr in enumerate(frames):
            if not fr:
                continue
            body = (b"\x00\x00\x01\xfa" + bytes([0x0e, 0x02])
                    + struct.pack("<H", len(fr)) + fr)
            self.sock.sendall(_HDR.pack(_MAGIC, _VERSION, self.session, self.number,
                                        0, 0, data_msgid, len(body)) + body)
            self.number += 1
            dt = t0 + (n + 1) * 0.04 - time.time()
            if dt > 0:
                time.sleep(dt)
        time.sleep(0.3)
        self.send(_TALK_START, {"Name": "OPTalk", "SessionID": self.sid,
                                "OPTalk": {"Action": "Stop", "AudioFormat": fmt}})
        time.sleep(0.2)

    # --- PTZ (OPPTZControl) ---
    def ptz(self, command, step=5, preset=-1, channel=0, pattern="Start"):
        return self.request(_PTZ, {
            "Name": "OPPTZControl", "SessionID": self.sid,
            "OPPTZControl": {"Command": command,
                             "Parameter": {"AUX": {"Number": 0, "Status": "On"},
                                           "Channel": channel, "MenuOpts": "Enter",
                                           "Pattern": pattern, "Preset": preset,
                                           "Step": step, "Tour": 0}}})


# =============================== API de alto nivel ============================

_DIRECOES = {
    "cima": "DirectionUp", "baixo": "DirectionDown",
    "esquerda": "DirectionLeft", "direita": "DirectionRight",
    "cima-esquerda": "DirectionLeftUp", "cima-direita": "DirectionRightUp",
    "baixo-esquerda": "DirectionLeftDown", "baixo-direita": "DirectionRightDown",
}


def _ffmpeg_decode(raw_bytes, destino):
    """Decodifica o bitstream bruto (H.265 ou H.264) para um JPG usando ffmpeg."""
    destino = pathlib.Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.parent / "_raw_stream.bin"
    tmp.write_bytes(raw_bytes)
    try:
        for fmt in ("hevc", "h264"):
            r = subprocess.run(
                ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", fmt,
                 "-i", str(tmp), "-frames:v", "1", "-q:v", "2", "-y", str(destino)],
                capture_output=True)
            if destino.exists() and destino.stat().st_size > 1000:
                return str(destino)
        raise CameraError("ffmpeg nao conseguiu decodificar o stream "
                          "(ffmpeg instalado? stream vazio?)")
    finally:
        try:
            tmp.unlink()
        except Exception:
            pass


def _audio_to_alaw(caminho):
    """Converte qualquer arquivo de audio (ou WAV) para G.711 A-law 8kHz mono cru."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(caminho),
                        "-ar", "8000", "-ac", "1", "-f", "alaw", "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise CameraError("ffmpeg falhou ao converter audio para A-law: "
                          + r.stderr.decode("utf-8", "replace")[:200])
    return r.stdout


def _tts_alaw(texto, voz="Microsoft Maria Desktop", rate=1):
    """Gera fala em portugues (SAPI Windows) e devolve bytes A-law 8kHz."""
    import tempfile
    d = pathlib.Path(tempfile.mkdtemp(prefix="xmtts_"))
    txt, wav, ps = d / "t.txt", d / "t.wav", d / "t.ps1"
    txt.write_text(texto, encoding="utf-8")
    ps.write_text(_TTS_PS1, encoding="utf-8")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                            "-File", str(ps), "-TextFile", str(txt), "-OutWav", str(wav),
                            "-Voice", voz, "-Rate", str(rate)], capture_output=True)
        if not wav.exists() or wav.stat().st_size < 100:
            raise CameraError("TTS (SAPI) nao gerou audio: "
                              + r.stderr.decode("utf-8", "replace")[:200])
        return _audio_to_alaw(wav)
    finally:
        for f in (txt, wav, ps):
            try:
                f.unlink()
            except Exception:
                pass
        try:
            d.rmdir()
        except Exception:
            pass


class Camera:
    def __init__(self, host=None, port=None, user=None, password=None, env=None):
        cfg = _load_env(env)
        self.host = host or cfg.get("CAM_HOST")
        self.port = int(port or cfg.get("CAM_PORT") or 34567)
        self.user = user or cfg.get("CAM_USER") or "admin"
        self.password = password if password is not None else cfg.get("CAM_PASS", "")
        self.tts_voice = cfg.get("CAM_TTS_VOICE") or "Microsoft Maria Desktop"
        if not self.host:
            raise CameraError("CAM_HOST nao definido (crie o .env ou passe host=).")
        self.pasta_fotos = pathlib.Path(__file__).resolve().parent / "fotos"

    def _sessao(self):
        d = _DVRIP(self.host, self.port)
        d.connect()
        d.login(self.user, self.password)
        return d

    # ---- foto ----
    def tirar_foto(self, caminho=None, stream="Main", segundos=2.5):
        """Captura um frame da camera e salva em JPG. Retorna o caminho do arquivo."""
        if caminho is None:
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            caminho = self.pasta_fotos / f"foto_{ts}.jpg"
        d = self._sessao()
        try:
            raw = d.grab_stream(seconds=segundos, stream=stream)
        finally:
            d.close()
        if not raw:
            raise CameraError("stream vazio (a camera nao enviou video).")
        return _ffmpeg_decode(raw, caminho)

    # ---- movimento ----
    def mover(self, direcao, duracao=1.0, step=5):
        """Move a camera em uma direcao por 'duracao' segundos e para.
        direcao: cima|baixo|esquerda|direita (e diagonais).
        O movimento e continuo: inicia (Preset 65535), espera 'duracao', para
        (mesmo comando com Preset -1). Retorna a resposta (Ret) da camera.
        """
        cmd = _DIRECOES.get(direcao.lower())
        if cmd is None:
            raise CameraError(f"direcao invalida: {direcao!r}. "
                              f"Use uma de: {', '.join(_DIRECOES)}")
        d = self._sessao()
        try:
            _, resp = d.ptz(cmd, step=step, preset=65535)   # inicia (sentinela de movimento)
            time.sleep(max(0.0, duracao))
            d.ptz(cmd, step=step, preset=-1)                # para
            return resp
        finally:
            try:
                d.ptz(cmd, step=step, preset=-1)            # garante parada
            except Exception:
                pass
            d.close()

    # ---- presets ----
    def salvar_posicao(self, numero, step=6):
        """Grava a posicao atual como preset 'numero' (1-255)."""
        d = self._sessao()
        try:
            _, resp = d.ptz("SetPreset", step=step, preset=int(numero))
            return resp
        finally:
            d.close()

    def ir_para_posicao(self, numero, step=6):
        """Move para o preset 'numero' previamente salvo."""
        d = self._sessao()
        try:
            _, resp = d.ptz("GotoPreset", step=step, preset=int(numero))
            return resp
        finally:
            d.close()

    # ---- audio (falar pelo alto-falante da camera) ----
    def falar(self, texto, rate=1, voz=None):
        """Fala 'texto' (TTS pt-BR) pelo alto-falante da camera, via OPTalk."""
        alaw = _tts_alaw(texto, voz or self.tts_voice, rate)
        d = self._sessao()
        try:
            d.optalk(alaw)
        finally:
            d.close()

    def tocar_audio(self, caminho):
        """Toca um arquivo de audio (qualquer formato que o ffmpeg leia) pela camera."""
        alaw = _audio_to_alaw(caminho)
        d = self._sessao()
        try:
            d.optalk(alaw)
        finally:
            d.close()


# ---- instancia padrao + funcoes de modulo (usam o .env) ----
_default = None

def _cam():
    global _default
    if _default is None:
        _default = Camera()
    return _default

def tirar_foto(caminho=None, stream="Main", segundos=2.5):
    return _cam().tirar_foto(caminho, stream, segundos)

def mover(direcao, duracao=1.0, step=6):
    return _cam().mover(direcao, duracao, step)

def salvar_posicao(numero):
    return _cam().salvar_posicao(numero)

def ir_para_posicao(numero):
    return _cam().ir_para_posicao(numero)

def falar(texto, rate=1, voz=None):
    return _cam().falar(texto, rate, voz)

def tocar_audio(caminho):
    return _cam().tocar_audio(caminho)


# =================================== CLI =====================================

def _main(argv):
    uso = ("uso:\n"
           "  python camera.py foto [caminho.jpg]\n"
           "  python camera.py mover <cima|baixo|esquerda|direita> [duracao_seg]\n"
           "  python camera.py salvar <n>\n"
           "  python camera.py ir <n>\n"
           "  python camera.py falar <texto...>\n"
           "  python camera.py tocar <arquivo_audio>\n")
    if not argv:
        print(uso); return 1
    acao = argv[0].lower()
    try:
        if acao == "foto":
            caminho = argv[1] if len(argv) > 1 else None
            print("foto salva em:", tirar_foto(caminho))
        elif acao == "mover":
            if len(argv) < 2:
                print(uso); return 1
            dur = float(argv[2]) if len(argv) > 2 else 1.0
            print("resposta da camera:", mover(argv[1], dur))
        elif acao == "salvar":
            print("resposta:", salvar_posicao(argv[1]))
        elif acao == "ir":
            print("resposta:", ir_para_posicao(argv[1]))
        elif acao == "falar":
            if len(argv) < 2:
                print(uso); return 1
            falar(" ".join(argv[1:]))
            print("falou.")
        elif acao == "tocar":
            if len(argv) < 2:
                print(uso); return 1
            tocar_audio(argv[1])
            print("tocou.")
        else:
            print(uso); return 1
    except (CameraError, OSError) as e:
        print("ERRO:", e); return 2
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
