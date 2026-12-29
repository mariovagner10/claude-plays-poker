#!/usr/bin/env python3
"""Ponte do poker: executa na camera os pedidos deixados em ponte/pedidos.

So aceita: foto, esperar, mover, salvar, ir, falar, apagar_foto, ping.
Nao abre porta de rede. Encerra com Ctrl+C ou sozinha apos 4 horas.
"""
import json, os, pathlib, re, subprocess, sys, time
from camera import Camera, LoginError

BASE = pathlib.Path(__file__).resolve().parent / "ponte"
PED, RES, FOTOS = BASE / "pedidos", BASE / "respostas", BASE / "fotos"
LIMITE = 4 * 3600


def miniatura(foto):
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(foto),
                        "-vf", "scale=64:36,format=gray", "-frames:v", "1",
                        "-f", "rawvideo", "-"], capture_output=True)
    if len(r.stdout) != 64 * 36:
        raise RuntimeError("nao consegui comparar a foto")
    return r.stdout


def diferenca(a, b):
    """Fracao de pontos que mudaram, descontando variacao geral de brilho."""
    ajuste = (sum(a) - sum(b)) / len(a)
    return sum(abs(x - y - ajuste) > 18 for x, y in zip(a, b)) / len(a)


def esperar(cam, foto, p):
    """Espera a cena mudar e depois ficar parada. Deixa a ultima foto salva."""
    fim = time.time() + min(float(p.get("segundos", 90)), 150)
    limiar = float(p.get("limiar", 0.01))
    cam.tirar_foto(foto, segundos=1.5)
    inicial = anterior = miniatura(foto)
    while time.time() < fim:
        cam.tirar_foto(foto, segundos=1.5)
        atual = miniatura(foto)
        if diferenca(inicial, atual) > limiar and diferenca(anterior, atual) <= limiar:
            return True
        anterior = atual
    return False


def executar(cam, ident, p):
    acao = p.get("acao")
    foto = FOTOS / f"{ident}.jpg"
    if acao == "ping":
        return {}
    if acao == "foto":
        cam.tirar_foto(foto)
        return {"foto": foto.name}
    if acao == "esperar":
        return {"mudou": esperar(cam, foto, p), "foto": foto.name}
    if acao == "mover":
        return {"camera": cam.mover(p["direcao"], min(float(p.get("duracao", 0.5)), 3))}
    if acao == "salvar":
        return {"camera": cam.salvar_posicao(int(p["n"]))}
    if acao == "ir":
        return {"camera": cam.ir_para_posicao(int(p["n"]))}
    if acao == "falar":
        cam.falar(str(p["texto"])[:400])
        return {}
    if acao == "apagar_foto":
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.jpg", p["foto"]):
            raise ValueError("nome de foto invalido")
        (FOTOS / p["foto"]).unlink(missing_ok=True)
        return {}
    raise ValueError(f"acao desconhecida: {acao}")


def main():
    for d in (PED, RES, FOTOS):
        d.mkdir(parents=True, exist_ok=True)
    for velho in PED.glob("*.json"):
        velho.unlink()
    cam, inicio = Camera(), time.time()
    print("Ponte ligada. Deixa esta janela aberta. Ctrl+C encerra.", flush=True)
    while time.time() - inicio < LIMITE:
        for arq in sorted(PED.glob("*.json")):
            ident = arq.stem
            try:
                p = json.loads(arq.read_text(encoding="utf-8"))
                arq.unlink()
                if not re.fullmatch(r"[A-Za-z0-9_-]+", ident):
                    continue
                print(time.strftime("%H:%M:%S"), p.get("acao"), flush=True)
                r = {"ok": True, **executar(cam, ident, p)}
                parar = False
            except Exception as e:
                arq.unlink(missing_ok=True)
                r = {"ok": False, "erro": f"{type(e).__name__}: {e}"}
                parar = isinstance(e, LoginError)
            tmp = RES / f"{ident}.tmp"
            tmp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, RES / f"{ident}.json")
            if parar:
                print("Login recusado. Parei para nao bloquear a conta:", r["erro"])
                return 2
        time.sleep(0.2)
    print("Limite de 4 horas atingido.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("Ponte encerrada.")
