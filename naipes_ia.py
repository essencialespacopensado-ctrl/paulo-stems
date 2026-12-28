# -*- coding: utf-8 -*-
"""
PAULO STEMS - motor do botao 03 SEPARAR NAIPES (IA de coral + nota + timbre)
Chamado por vozes.py. Entrada e saida iguais as do motor antigo:
  progresso.json, naipes.json, naipe_1.wav (mais agudo) ... naipe_N.wav (mais grave)
A soma das trilhas e igual ao original.
"""
import os, re, sys, json, time, argparse, subprocess, tempfile, shutil, itertools, threading, logging
import glob
import numpy as np

VERSAO = "4.0"
SR = 44100
AQUI = os.path.dirname(os.path.abspath(__file__))
M_CORAL = "model_chorus_bs_roformer_ep_267_sdr_24.1275.ckpt"
M_LEAD = "mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956.ckpt"
JAN, PASSO = 1.6, 0.4            # janela do reconhecimento de timbre (s)


# ------------------------------------------------------------------ progresso (formato lido pelo painel)
class Progresso:
    def __init__(self, pasta, fases):
        self.pasta, self.arq = pasta, os.path.join(pasta, "progresso.json")
        self.f = [{"nome": n, "pct": 0.0} for n in fases]
        self.i, self.status, self.erro, self.faixa, self.vivo = 0, "rodando", "", None, True
        self.lock = threading.Lock(); self._grava()
        threading.Thread(target=self._pulso, daemon=True).start()

    def _grava(self):
        with self.lock:
            d = {"status": self.status, "erro": self.erro, "etapa": self.f[self.i]["nome"],
                 "fases": self.f, "t": time.time()}
            tmp = self.arq + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            for _ in range(40):                  # no Windows o painel pode estar lendo
                try:
                    os.replace(tmp, self.arq); return
                except PermissionError:
                    time.sleep(0.05)

    def _pulso(self):
        while self.vivo:
            time.sleep(1)
            if self.vivo and os.path.exists(os.path.join(self.pasta, "CANCELAR")):
                for d in glob.glob(os.path.join(glob.escape(self.pasta), "tmp_*")):
                    shutil.rmtree(d, ignore_errors=True)       # nao deixar lixo no disco
                self.fim("cancelado"); os._exit(3)
            if self.vivo:
                self._grava()

    def fase(self, nome, pct=0):
        k = next(j for j, f in enumerate(self.f) if f["nome"] == nome)
        for f in self.f[:k]: f["pct"] = 100.0
        self.i = k; self.f[k]["pct"] = round(max(self.f[k]["pct"], float(pct)), 1)
        self._grava(); print(f"[{pct:.0f}%] {nome}", flush=True)

    def parcial(self, p):                        # % da IA em tempo real
        if self.faixa:
            a, b = self.faixa; f = self.f[self.i]; f["pct"] = round(max(f["pct"], a + (b - a) * p / 100), 1)

    def fim(self, status, erro=""):
        self.vivo = False; self.status, self.erro = status, erro
        if status == "ok":
            for f in self.f: f["pct"] = 100.0
        self._grava(); print("FIM", status, erro, flush=True)


class Espiao:
    """Grava o log e tira dele a % que a IA mostra."""
    def __init__(self, arq, ref): self.arq, self.ref = arq, ref
    def write(self, t):
        m = re.findall(r"(\d{1,3})%\|", t)
        if m and self.ref[0]: self.ref[0].parcial(int(m[-1]))
        if not m or m[-1] == "100": self.arq.write(t)
        return len(t)
    def flush(self): self.arq.flush()
    def isatty(self): return False


# ------------------------------------------------------------------ apoio
def achar_ffmpeg():
    if shutil.which("ffmpeg"):
        return
    loc = os.environ.get("LOCALAPPDATA", "")
    cand = [os.path.join(loc, "Microsoft", "WinGet", "Links")]
    pk = os.path.join(loc, "Microsoft", "WinGet", "Packages")
    if loc and os.path.isdir(pk):
        cand += [r for r, _, a in os.walk(pk) if "ffmpeg.exe" in a]
    for c in cand:
        if os.path.isfile(os.path.join(c, "ffmpeg.exe")):
            os.environ["PATH"] = c + os.pathsep + os.environ.get("PATH", ""); return


def pasta_modelo(modelo):
    """Usa o modelo ja baixado, esteja onde estiver; o que faltar vai para o D: (o C: do Paulo e cheio)."""
    ia = os.path.join("D:" + os.sep, "PauloStems_IA")
    cand = [os.environ.get("AUDIO_SEPARATOR_MODEL_DIR", ""), os.path.join(ia, "modelos_naipes"), os.path.join(ia, "modelos"),
            os.path.join(AQUI, "modelos"), os.path.join(AQUI, "models"), "D:\\tmp\\audio-separator-models",
            "C:\\tmp\\audio-separator-models", "/tmp/audio-separator-models"]
    if os.path.isdir(ia):
        cand += [d for d in glob.glob(os.path.join(ia, "*")) + glob.glob(os.path.join(ia, "*", "*")) if os.path.isdir(d)]
    for c in cand:
        if c and os.path.isfile(os.path.join(c, modelo)): return c
    # pasta propria: se fosse em "modelos", os outros botoes passariam a procurar tudo la e baixariam de novo
    d = cand[0] or (cand[1] if os.name == "nt" and os.path.isdir("D:" + os.sep) else cand[3])
    os.makedirs(d, exist_ok=True)
    return d


def ler(caminho, ini=None, fim=None):
    import soundfile as sf
    fd, tmp = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", caminho]
    if ini:
        cmd += ["-ss", str(ini)]
    if fim:
        cmd += ["-t", str(fim - (ini or 0))]
    cmd += ["-vn", "-ac", "2", "-ar", str(SR), "-c:a", "pcm_f32le", tmp]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                           creationflags=0x08000000 if os.name == "nt" else 0)
        if r.returncode:
            raise RuntimeError("Nao consegui ler o audio: " + r.stderr[-200:])
        x, _ = sf.read(tmp, dtype="float32", always_2d=True)
    finally:
        os.remove(tmp)
    if len(x) < SR:
        raise RuntimeError("Audio curto demais (menos de 1 segundo).")
    return x


def gravar(caminho, x):
    import soundfile as sf
    sf.write(caminho, x.astype(np.float32), SR, subtype="FLOAT")


def db(a, b):
    return 10 * np.log10((float(np.mean(a ** 2)) + 1e-14) / (float(np.mean(b ** 2)) + 1e-14))


# ------------------------------------------------------------------ IA
class IA:
    def __init__(self, tmp, modo):
        self.tmp, self.modo, self.sep, self.atual, self.n = tmp, modo, None, None, 0

    def rodar(self, x, modelo, a, b):
        """Devolve (faixa a, faixa b). a/b sao os nomes dados pelo modelo."""
        from audio_separator.separator import Separator
        import soundfile as sf
        if self.atual != modelo:
            self.sep = None; self.dir = pasta_modelo(modelo)
            ov = {"rapido": 2, "maximo": 8}.get(self.modo, 4)
            self.sep = Separator(output_dir=self.tmp, output_format="WAV", model_file_dir=self.dir,
                                 log_level=logging.WARNING, normalization_threshold=1.0,
                                 mdxc_params={"segment_size": 256, "override_model_segment_size": False,
                                              "batch_size": 1, "overlap": ov, "pitch_shift": 0})
            for tent in range(3):                # download pode cair
                try:
                    self.sep.load_model(model_filename=modelo); break
                except Exception:
                    p = os.path.join(self.dir, modelo)
                    if tent == 2:
                        raise
                    if os.path.isfile(p):        # guarda o arquivo incompleto fora do caminho
                        os.replace(p, p + ".incompleto")
                    time.sleep(3)
            self.atual = modelo
        self.n += 1
        pico = max(float(np.abs(x).max()), 1e-6); g = 0.7 / pico
        ent = os.path.join(self.tmp, f"e{self.n}.wav"); gravar(ent, x * g)
        na, nb = f"s{self.n}_a", f"s{self.n}_b"
        nomes = {}
        for v in (a, a.lower(), a.capitalize()): nomes[v] = na
        for v in (b, b.lower(), b.capitalize()): nomes[v] = nb
        self.sep.separate(ent, nomes)
        res = []
        for nm in (na, nb):
            p = os.path.join(self.tmp, nm + ".wav")
            if not os.path.isfile(p):
                raise RuntimeError(f"A IA {modelo} nao gerou a faixa {nm}")
            y, _ = sf.read(p, dtype="float32", always_2d=True)
            y = y[:len(x)] / g
            res.append(np.pad(y, ((0, len(x) - len(y)), (0, 0)))); os.remove(p)
        os.remove(ent)
        return res


# ------------------------------------------------------------------ timbre
class Timbre:
    """Impressao digital da voz (codificador de locutor GE2E, pesos do Resemblyzer, Apache 2.0)."""
    def __init__(self):
        import torch
        self.t = torch
        ck = torch.load(os.path.join(AQUI, "timbre.pt"), map_location="cpu", weights_only=True)["model_state"]; ck = {k: v.float() for k, v in ck.items()}
        self.lstm = torch.nn.LSTM(40, 256, 3, batch_first=True); self.lin = torch.nn.Linear(256, 256)
        self.lstm.load_state_dict({k[5:]: v for k, v in ck.items() if k.startswith("lstm.")})
        self.lin.load_state_dict({k[7:]: v for k, v in ck.items() if k.startswith("linear.")})

    def janelas(self, x):
        """-> (T,256) vetores e (T,) energia; uma linha a cada PASSO segundos."""
        import librosa
        y = librosa.resample(x.mean(1), orig_sr=SR, target_sr=16000)
        n, h = int(JAN * 16000), int(PASSO * 16000)
        T = max(1, int(np.ceil(len(x) / SR / PASSO)))
        y = np.pad(y, (n // 2, n + T * h))
        W = np.stack([y[i * h:i * h + n] for i in range(T)])
        en = (W[:, n // 2 - h:n // 2 + h] ** 2).mean(1)
        W = W * (10 ** (-30 / 20) / (np.sqrt((W ** 2).mean(1, keepdims=True)) + 1e-9))
        M = librosa.feature.melspectrogram(y=W, sr=16000, n_fft=400, hop_length=160, n_mels=40)
        M = np.swapaxes(M, 1, 2)[:, :160].astype(np.float32)
        out = []
        with self.t.no_grad():
            for i in range(0, T, 64):
                _, (hd, _) = self.lstm(self.t.from_numpy(M[i:i + 64]))
                out.append(self.t.relu(self.lin(hd[-1])).numpy())
        E = np.concatenate(out)
        return E / (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9), en


def duas_vozes(a, b):
    """Fracao do tempo em que as faixas cantam notas DIFERENTES ao mesmo tempo (0 = migalhas de uma voz so)."""
    import librosa
    q, F = SR // 20, []
    for f in (a, b):
        y = librosa.resample(f.mean(1), orig_sr=SR, target_sr=16000)
        F.append(librosa.pyin(y, fmin=75, fmax=900, sr=16000, frame_length=1024, hop_length=800)[0])
    m = min(len(a) // q, len(F[0]), len(F[1]))
    ea, eb = [(f[:m * q].reshape(m, -1) ** 2).mean(1) for f in (a, b)]
    mx = np.maximum(ea, eb); at = mx > np.percentile(mx, 95) * 1e-2
    if not at.any(): return 0.0
    iv = 12 * np.log2(F[0][:m] / F[1][:m]); ok = at & (np.minimum(ea, eb) > 0.05 * mx) & ~np.isnan(iv)
    dif = np.abs(np.nan_to_num(iv)[:, None] - np.array([0, 12, 19, 24, -12, -19, -24])).min(1) > 0.7
    return float((ok & dif).sum() / at.sum())


def _unit(v):
    return v / (np.linalg.norm(v) + 1e-9)


def mesma_pessoa(a, b, tim):
    """A IA de coral as vezes reparte UMA voz entre homens e mulheres (falso tenor): mesma nota e mesmo timbre."""
    import librosa
    fs = [librosa.yin(librosa.resample(f.mean(1), orig_sr=SR, target_sr=16000), fmin=80, fmax=900, sr=16000,
                      frame_length=1024, hop_length=800) for f in (a, b)]
    q = SR // 20; m = min(len(a) // q, len(fs[0]), len(fs[1]))
    ea, eb = [(f[:m * q].reshape(m, -1) ** 2).mean(1) for f in (a, b)]
    mx = np.maximum(ea, eb); ok = (mx > np.percentile(mx, 95) * 1e-2) & (np.minimum(ea, eb) > mx * 0.02)
    uni = float((np.abs(12 * np.log2(fs[0][:m] / fs[1][:m]))[ok] < 0.7).mean()) if ok.sum() > 5 else 0.0
    v = []
    for f in (a, b):
        E, e = tim.janelas(f); v.append(_unit((E * np.sqrt(e)[:, None]).sum(0)))
    cos = float(v[0] @ v[1]); print("mesma pessoa? timbre %.2f mesma nota %.2f" % (cos, uni), flush=True)
    return cos > 0.85 and uni > 0.5


def seguir_cantores(folhas, refs, tim, pares=()):
    """
    Impede que as trilhas troquem de cantor no meio da musica. Em cada janela escolhe
    a combinacao folha->cantor cujo timbre mais combina, com custo para trocar.
    refs: {indice do cantor: vetor de timbre}. Devolve (faixas, n_trocas).
    """
    K = len(folhas)
    if K < 2:
        return folhas, 0
    dados = [tim.janelas(f) for f in folhas]
    E = np.stack([d[0] for d in dados]); en = np.stack([d[1] for d in dados])     # K,T
    T = E.shape[1]
    lim = en.max(1, keepdims=True) * 10 ** (-3.0)
    w = np.sqrt(np.clip(en / (np.percentile(en, 90, axis=1, keepdims=True) + 1e-12), 0, 1)) * (en > lim)
    # vozes divididas pela nota ja seguem a melodia: sem solo marcado, nao destrocar pelo timbre
    perms = np.array([p for p in itertools.permutations(range(K))
                      if all(p[i] != j and p[j] != i for i, j in pares)])
    quieto = w.sum(0) < 0.3
    dif = (perms[:, None] != perms[None]).any(-1).astype(np.float32)
    inicios = [np.stack([refs.get(k, _unit((E[k] * w[k][:, None]).sum(0))) for k in range(K)])]
    if len(refs) < K:                       # no mesmo instante, faixas diferentes = cantores diferentes
        bom = w.min(0); jan = 6
        for t in sorted(range(0, max(1, T - jan), 3), key=lambda t: -bom[t:t + jan].sum())[:12]:
            inicios.append(np.stack([refs.get(k, _unit((E[k, t:t + jan] * (w[k, t:t + jan, None] + 1e-6)).sum(0))) for k in range(K)]))
    def ajustar(C):
        C = C.copy(); cam = None
        for _ in range(6):
            S = np.einsum("ktd,sd->kts", E, C) * w[:, :, None]                    # K,T,cantor
            P = np.stack([sum(S[l, :, p[l]] for l in range(K)) for p in perms], 1)
            custo = np.where(quieto, 0.15, 0.6); D = P[0].copy()
            if refs: pass
            else: D[1:] -= 0.3
            volta = np.zeros((T, len(perms)), int)
            for t in range(1, T):
                A = D[:, None] - dif * custo[t]
                volta[t] = A.argmax(0); D = A.max(0) + P[t]
            novo = np.zeros(T, int); novo[-1] = D.argmax()
            for t in range(T - 1, 0, -1): novo[t - 1] = volta[t, novo[t]]
            if cam is not None and (novo == cam).all(): break
            cam = novo
            for s in range(K):
                acc = sum((E[l] * (w[l] * (perms[cam][:, l] == s))[:, None]).sum(0) for l in range(K))
                if np.linalg.norm(acc) > 0: C[s] = _unit(_unit(acc) + refs[s]) if s in refs else _unit(acc)
        return float(D.max()), cam
    base = ajustar(inicios[0]); cand = [ajustar(c) for c in inicios[1:]]
    melhor = max(cand + [base], key=lambda c: c[0])
    # so troca se o ganho for claro: na duvida, fica como a IA entregou
    cam = melhor[1] if melhor[0] > base[0] + 0.01 * w.sum() else base[1]
    # aplica as trocas no ponto mais silencioso perto da fronteira, com fusao de 40 ms
    n = len(folhas[0]); total = sum(np.abs(f).mean(1) for f in folhas)
    pontos, atual = [(0, cam[0])], cam[0]
    for t in range(1, T):
        if cam[t] != atual:
            c = int((t - 0.5) * PASSO * SR); a, b = max(0, c - SR // 3), min(n, c + SR // 3)
            q = 441; blocos = total[a:a + (b - a) // q * q].reshape(-1, q).mean(1)
            pontos.append((a + int(blocos.argmin()) * q, cam[t]) if len(blocos) else (c, cam[t])); atual = cam[t]
    out = [np.zeros_like(folhas[0]) for _ in range(K)]
    xf = int(0.04 * SR)
    for i, (ini, p) in enumerate(pontos):
        fim = pontos[i + 1][0] if i + 1 < len(pontos) else n
        g = np.zeros(n, np.float32); g[ini:fim] = 1
        if ini: r = min(xf, n - ini); g[ini:ini + r] = np.linspace(0, 1, xf, dtype=np.float32)[:r]
        if fim < n: r = min(xf, n - fim); g[fim:fim + r] = np.linspace(1, 0, xf, dtype=np.float32)[:r]
        for l in range(K): out[perms[p][l]] += folhas[l] * g[:, None]
    return out, len(pontos) - 1


# ------------------------------------------------------------------ duas vozes parecidas: divide pela nota
def dividir_por_nota(x, bonus=-0.02):
    """
    Para vozes do mesmo tipo cantando a mesma letra (a IA nao distingue): acha as duas
    notas em cada instante, segue as duas melodias e reparte cada harmonico.
    Devolve (aguda, grave, certeza 0..1).
    """
    from scipy.signal import stft, istft
    N, HP, FMAX = 4096, 1024, 5500
    kw = dict(fs=SR, nperseg=N, noverlap=N - HP)
    fr = np.arange(N // 2 + 1) * SR / N; nb = int(FMAX * N / SR); fb = fr[:nb]
    mono = np.abs(stft(x.mean(1), **kw)[2])[:nb].T.astype(np.float32); T = len(mono)
    en = (mono ** 2).sum(1); ativo = en > np.percentile(en, 95) * 10 ** (-3.0)
    P = np.sqrt(mono / (mono.max(1, keepdims=True) + 1e-9))
    from scipy.ndimage import uniform_filter1d
    P = np.clip(P - 1.25 * uniform_filter1d(P, 25, axis=1) , 0, None)              # so os picos (tira chiado)
    grade = 80 * 2 ** (np.arange(0, 12 * 5 * 3.75) / 60); G = len(grade)           # 20 cents, 80-1076 Hz
    def pente(f0, larg=0.9):
        h = np.maximum(np.round(fb / f0), 1); d = (fb - h * f0) / (SR / N)
        return np.exp(-0.5 * (d / larg) ** 2).astype(np.float32) * (h <= 20)
    PT = np.stack([pente(f) for f in grade]); peso = 1 / np.sqrt(np.maximum(fb, 150) / 150)
    H = np.arange(1, 7)
    def nos(fs): return np.clip(np.round(fs * N / SR).astype(int), 0, nb - 2)
    ih, im = nos(grade[:, None] * H), nos(grade[:, None] * (H - 0.5))
    wh = 0.8 ** (H - 1)
    Pm = np.maximum(np.maximum(P, np.roll(P, 1, 1)), np.roll(P, -1, 1))
    sal = (Pm[:, ih] * wh).sum(2) - 0.55 * (P[:, im] * wh).sum(2)                    # T,G
    NC = 14; C = np.zeros((T, NC), int)
    pk = sal * ((sal >= np.roll(sal, 1, 1)) & (sal >= np.roll(sal, -1, 1))) + sal * 1e-3
    C = np.argsort(-pk, 1)[:, :NC]
    ia, ib = np.triu_indices(NC, 1); ns = NC + len(ia)                               # estados: 1 voz ou par
    score = np.zeros((T, ns), np.float32); logc = np.log2(grade)
    for t in range(T):
        if not ativo[t]: continue
        c = C[t]; p = P[t] * peso; tot = p.sum() + 1e-9; K = PT[c]; e = K @ p / tot
        tam = K @ peso / peso.sum()                                                  # pente denso explica tudo: descontar
        falta = (Pm[t][ih[c]] < 0.03)[:, :5].mean(1) * 0.5
        uni = np.minimum(K[ia], K[ib]) @ p / tot
        q = e - 0.7 * tam - falta
        score[t, :NC] = q
        dp = np.abs(logc[c[ia]] - logc[c[ib]]) * 12
        score[t, NC:] = q[ia] + q[ib] - uni + 0.7 * (np.minimum(K[ia], K[ib]) @ peso) / peso.sum() + bonus - (dp < 0.8) * 1.0
    a = np.concatenate([np.stack([np.arange(NC)] * 2), np.stack([ia, ib])], 1)
    cent = logc[C]; hi = np.maximum(cent[:, a[0]], cent[:, a[1]]) * 12; lo = np.minimum(cent[:, a[0]], cent[:, a[1]]) * 12
    volta = np.zeros((T, ns), np.int16); D = score[0].copy()
    mult = (np.arange(ns) >= NC)
    for t in range(1, T):                                                            # melodia nao pula sem motivo
        dh, dl = np.abs(hi[t][:, None] - hi[t - 1]), np.abs(lo[t][:, None] - lo[t - 1])
        par = mult[:, None] & mult
        cus = np.where(par, np.minimum(dh, 7) + np.minimum(dl, 7), np.minimum(dh, dl).clip(0, 7) + 1.5 * (mult[:, None] != mult))
        A = D - 0.03 * cus; volta[t] = A.argmax(1); D = A.max(1) + 2.0 * score[t]
    st = np.zeros(T, int); st[-1] = D.argmax()
    for t in range(T - 1, 0, -1): st[t - 1] = volta[t, st[t]]
    r = np.arange(T); f_hi, f_lo = 2 ** (hi[r, st] / 12), 2 ** (lo[r, st] / 12); dois = mult[st] & ativo
    iv = 12 * np.log2(f_hi / f_lo); oitava = np.abs(iv - 12 * np.round(iv / 12)) < 0.6     # oitava exata costuma ser fantasma
    certeza = float((dois & ~oitava).sum() / max(1, ativo.sum()))
    if not dois.any(): return x, np.zeros_like(x), 0.0
    # registro tipico de cada voz (para saber de quem e a nota quando so uma canta)
    rh, rl = np.median(np.log2(f_hi[dois])), np.median(np.log2(f_lo[dois]))
    # afinacao fina pelos harmonicos
    def fino(f, t):
        cs = f * 2 ** (np.linspace(-25, 25, 11) / 1200)
        v = [np.interp(np.arange(1, 9) * c, fb, mono[t]).sum() for c in cs]; return cs[int(np.argmax(v))]
    Mh, Ml = np.full((len(fr), T), 0.5, np.float32), None
    nf = len(fr); passo = SR / N; amp0 = np.zeros((2, 60))
    def env(f, outro, t):
        """volume dos harmonicos; os que batem com a outra voz sao estimados pelos vizinhos"""
        k = np.arange(1, min(60, int(16000 / f)) + 1); pos = k * f
        full = np.abs(MAG[:, t]); v = np.maximum(np.interp(pos, fr, full), 1e-7)
        if outro:
            d = np.abs(pos - np.round(pos / outro).clip(1) * outro) / passo; livre = d > 2.2
            if livre.sum() >= 2: v[~livre] = np.minimum(np.exp(np.interp(k[~livre], k[livre], np.log(v[livre]))), v[~livre])
        return pos, v
    MAG = np.abs(stft(x.mean(1), **kw)[2])
    from scipy.special import expit
    for t in range(T):
        if not ativo[t]: continue
        if not dois[t]:
            l = np.log2(f_hi[t]); Mh[:, t] = expit((l - (rh + rl) / 2) * 24); continue
        a1, a2 = fino(f_hi[t], t), fino(f_lo[t], t); W = []
        for f, o in ((a1, a2), (a2, a1)):
            pos, v = env(f, o, t); h = np.clip(np.round(fr / f).astype(int), 1, len(pos)) - 1
            larg = 1.0 + 0.010 * pos[h] / passo * 0.35                               # vibrato alarga os agudos
            W.append((v[h] * np.exp(-0.5 * ((fr - pos[h]) / passo / larg) ** 2)) ** 2 + (1e-3 * v[h]) ** 2)
        Mh[:, t] = W[0] / (W[0] + W[1] + 1e-20)
    alto = np.zeros_like(x)
    for c in range(2):
        Z = stft(x[:, c], **kw)[2]; y = istft(Z * Mh, **kw)[1][:len(x)]; alto[:len(y), c] = y
    return alto, x - alto, certeza


# ------------------------------------------------------------------ nada sobra, nada falta
def fechar_soma(x, faixas):
    """Entrega o que a IA deixou de fora a quem canta naquela frequencia. Soma final = original."""
    from scipy.signal import stft, istft
    res = x - sum(faixas); n = len(x); K = len(faixas)
    out = [f.copy() for f in faixas]; bl, pad = 30 * SR, SR
    for ini in range(0, n, bl):
        a, b = max(0, ini - pad), min(n, ini + bl + pad)
        for c in range(2):
            kw = dict(fs=SR, nperseg=4096, noverlap=3072)
            if b - a < 4096: continue
            M = np.stack([np.abs(stft(f[a:b, c], **kw)[2]) ** 2 for f in faixas]) + 1e-12
            M /= M.sum(0); R = stft(res[a:b, c], **kw)[2]
            i0, i1 = ini - a, min(ini + bl, n) - a
            for k in range(K):
                s = istft(R * M[k], **kw)[1][:b - a]; s = np.pad(s, (0, b - a - len(s)))
                out[k][ini:ini + i1 - i0, c] += s[i0:i1]
    out[int(np.argmax([np.mean(o ** 2) for o in out]))] += x - sum(out)       # erro numerico
    return out


# ------------------------------------------------------------------ nomes
def nota_media(x):
    import librosa
    y = librosa.resample(x.mean(1), orig_sr=SR, target_sr=16000)
    e = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]
    f = librosa.yin(y, fmin=70, fmax=1000, sr=16000, frame_length=1024, hop_length=256)
    m = min(len(e), len(f)); e, f = e[:m], f[:m]
    sel = e > np.percentile(e, 95) * 0.15
    if not sel.any(): return 0.0, 0.0, 0.0
    return tuple(float(v) for v in np.percentile(f[sel], [50, 8, 92]))


def _num(nome, n, i): return nome if n == 1 else f"{nome} {i}"


def nomear(grupos, notas):
    """Regra do Paulo. Feminino: a mais grave e CONTRALTO, as outras SOPRANO.
    Masculino: tenores em cima, baritonos no meio, BAIXO embaixo."""
    nomes = [None] * len(grupos)
    for g in ("F", "M"):
        ids = sorted([i for i in range(len(grupos)) if grupos[i] == g], key=lambda i: -notas[i]); n = len(ids)
        if not n: continue
        if g == "F": t = ["SOPRANO"] if n == 1 else [_num("SOPRANO", n - 1, i + 1) for i in range(n - 1)] + ["CONTRALTO"]
        elif n == 1: t = ["TENOR" if notas[ids[0]] >= 233 else "BARITONO" if notas[ids[0]] >= 165 else "BAIXO"]
        else:
            nt = (n - 1 + 1) // 2; nb = n - 1 - nt
            t = [_num("TENOR", nt, i + 1) for i in range(nt)] + [_num("BARITONO", nb, i + 1) for i in range(nb)] + ["BAIXO"]
        for i, nm in zip(ids, t): nomes[i] = nm
    return nomes


def nome_nota(hz):
    if not hz or hz < 20: return "?"
    m = int(round(69 + 12 * np.log2(hz / 440)))
    return ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][m % 12] + str(m // 12 - 1)


# ------------------------------------------------------------------ fluxo
F_LER, F_HM, F_IA, F_TIM, F_SOMA, F_SAL = ("Ler as vozes", "IA: separar homens e mulheres", "IA: achar cada cantor",
    "Reconhecer o timbre de cada um", "Devolver as frequencias que sobraram", "Salvar trilhas")


def fases(grupo):
    return [F_LER] + ([F_HM] if grupo in ("misto", "auto") else []) + [F_IA, F_TIM, F_SOMA, F_SAL]


def separar(entrada, pasta, vozes, grupo, refs_txt, modo, prog, tmp):
    t0 = time.time()
    prog.fase(F_LER, 10); x = ler(entrada); dur = len(x) / SR
    if float(np.abs(x).max()) < 1e-4: raise RuntimeError("O audio esta em silencio.")
    refs_seg = []; aviso = ""
    for r in refs_txt:
        nome, tr = r.rsplit("=", 1); a, b = [float(v) for v in tr.split("-")]
        a, b = max(0, a), min(dur, b)
        if b - a < 1.0: aviso = f"Regiao {nome} ignorada: menos de 1 segundo"; continue
        refs_seg.append((nome.strip().upper(), a, b))
    nomes_ref = list(dict.fromkeys(r[0] for r in refs_seg))
    if vozes and len(nomes_ref) > vozes: vozes = len(nomes_ref)
    ia = IA(tmp, modo); tim = Timbre()
    if grupo == "feminino": folhas = [("F", x)]
    elif grupo == "masculino": folhas = [("M", x)]
    else:
        prog.fase(F_HM, 1); prog.faixa = (2, 98)
        H, M = ia.rodar(x, M_CORAL, "male", "female"); prog.faixa = None
        folhas = [(g, f) for g, f in (("F", M), ("M", H)) if db(f, x) > -20]      # abaixo disso e vazamento
        if len(folhas) == 2 and mesma_pessoa(folhas[0][1], folhas[1][1], tim):
            maior = "F" if np.mean(M ** 2) >= np.mean(H ** 2) else "M"
            folhas = [(maior, M + H)]
        del H, M
    prog.fase(F_IA, 1)
    MAXV = vozes or 6
    alvo = max(vozes, len(nomes_ref))
    tentadas, fila, pares, metodo = {}, 0, [], {}; previsto = max(1, 2 * (vozes or 3) - 2 - (len(folhas) - 1))
    while len(folhas) < MAXV:
        for g, f in folhas:
            if id(f) in tentadas: continue
            fila += 1
            p0, p1 = [min(96, 100 * v / previsto) for v in (fila - 1, fila)]
            prog.fase(F_IA, p0); prog.faixa = (p0, p1)
            p, h = ia.rodar(f, M_LEAD, "Vocals", "Instrumental"); prog.faixa = None
            ev_ia = duas_vozes(p, h) if min(db(p, f), db(h, f)) >= -13 else 0.0
            ev_nota, notas2 = 0.0, None
            if ev_ia < 0.3 and dividir_por_nota(f)[2] > 0.12:
                notas2 = dividir_por_nota(f, 0.08)[:2]; ev_nota = duas_vozes(*notas2)
            print("teste:", g, "ia %.2f nota %.2f" % (ev_ia, ev_nota), flush=True)
            tentadas[id(f)] = [ev_ia, p, h, f, ev_nota, notas2]               # guarda f: id nao se repete
        def res(i): return tentadas[id(folhas[i][1])]
        i = max(range(len(folhas)), key=lambda i: max(res(i)[0], res(i)[4])); g, f = folhas[i]
        pia, pnota = res(i)[0], res(i)[4]
        if max(pia, pnota) < (0.08 if len(folhas) < alvo else 0.25): break           # nao ha outra voz
        if pia >= pnota:                                              # a IA achou outra voz
            p, h = res(i)[1:3]; metodo["ia"] = metodo.get("ia", 0) + 1
        else:                                                                        # mesma letra: divide pela nota
            p, h = res(i)[5]; pares.append((p, h)); metodo["nota"] = metodo.get("nota", 0) + 1
        print("divisao:", g, "ia %.2f nota %.2f" % (pia, pnota), flush=True)
        folhas[i:i + 1] = [(g, p), (g, h)]
        if len(folhas) >= MAXV: break
    if len(folhas) < alvo:
        aviso += (". " if aviso else "") + f"Voce pediu {alvo} vozes, mas so achei {len(folhas)} cantando"
    grupos = [g for g, _ in folhas]; faixas = [f for _, f in folhas]; K = len(faixas)
    ix = lambda y: next((k for k, f in enumerate(faixas) if f is y), -1)
    pares = [(ix(p), ix(h)) for p, h in pares]; pares = [q for q in pares if min(q) >= 0]
    tentadas.clear()
    ia.sep = None
    prog.fase(F_TIM, 5)
    refs = {}; fixos = {}
    if nomes_ref:
        ruins = []
        for nm, a, b in list(refs_seg):                                            # o trecho marcado e mesmo um solo?
            tr = sorted([f[int(a * SR):int(b * SR)] for f in faixas], key=lambda f: -float(np.mean(f ** 2)))
            if K > 1 and max(duas_vozes(tr[0], f) for f in tr[1:]) > 0.3: ruins.append(nm); refs_seg.remove((nm, a, b))
        nomes_ref = [n for n in nomes_ref if n in {q[0] for q in refs_seg}]
        if ruins: aviso = (aviso + ". " if aviso else "") + "Ignorei a regiao " + ", ".join(ruins) + ": tem mais de uma voz ali"
    if nomes_ref:
        vet = {}
        for nm in nomes_ref:
            vs = []
            for n2, a, b in refs_seg:
                if n2 == nm:
                    Ev, en = tim.janelas(x[int(a * SR):int(b * SR)]); vs.append(Ev[en > en.max() * 0.01])
            vet[nm] = _unit(np.concatenate(vs).mean(0))
        med = []
        for f in faixas:
            Ev, en = tim.janelas(f); med.append(_unit((Ev * np.sqrt(en)[:, None]).sum(0)))
        usar = nomes_ref[:K]                                                       # casa solo -> faixa
        best = max(itertools.permutations(range(K), len(usar)),
                   key=lambda p: sum(float(vet[u] @ med[k]) for u, k in zip(usar, p)))
        for u, k in zip(usar, best): refs[k] = vet[u]; fixos[k] = u
    faixas, trocas = seguir_cantores(faixas, refs, tim, () if refs else pares)
    prog.fase(F_SOMA, 5); faixas = fechar_soma(x, faixas)
    prog.fase(F_SAL, 5)
    det = [nota_media(f) for f in faixas]; notas = [d[0] for d in det]; nomes = nomear(grupos, notas)
    for k, u in fixos.items(): nomes[k] = u
    vistos = {}
    for k in range(K):
        if k in fixos: vistos[nomes[k]] = 1
    for k in range(K):
        if k in fixos: continue
        b, j = nomes[k], 1
        while nomes[k] in vistos: j += 1; nomes[k] = f"{b} {j}"
        vistos[nomes[k]] = 1
    saida = []
    for j, k in enumerate(sorted(range(K), key=lambda k: -notas[k]), 1):
        arq = f"naipe_{j}.wav"; gravar(os.path.join(pasta, arq), faixas[k])
        saida.append({"arquivo": arq, "nome": nomes[k], "nota_media": nome_nota(notas[k]),          # ordem lida pelo painel
                      "faixa": nome_nota(det[k][1]) + "-" + nome_nota(det[k][2]), "nivel_db": round(db(faixas[k], x), 1)})
    tipos = set(grupos); g = "misto" if len(tipos) == 2 else "feminino" if "F" in tipos else "masculino"
    rel = {"vozes": K, "grupo": g, "naipes": saida, "versao": VERSAO, "aviso": aviso, "metodo": metodo,
           "trocas_corrigidas": trocas, "soma_x_original_db": round(db(x - sum(faixas), x), 1),
           "duracao_s": round(dur, 1), "tempo_s": round(time.time() - t0)}
    with open(os.path.join(pasta, "naipes.json"), "w", encoding="utf-8") as f: json.dump(rel, f, ensure_ascii=False, indent=1)
    return rel


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("entrada"); ap.add_argument("pasta")
    ap.add_argument("--vozes", type=int, default=0, choices=range(0, 7))
    ap.add_argument("--grupo", default="auto", choices=["auto", "feminino", "masculino", "misto"])
    ap.add_argument("--ref", action="append", default=[]); ap.add_argument("--modo", default="rapido", choices=["rapido", "normal", "maximo"])
    ap.add_argument("--log", default="")
    a = ap.parse_args(); os.makedirs(a.pasta, exist_ok=True)
    with open(os.path.join(a.pasta, "motor.pid"), "w") as f: f.write(str(os.getpid()))
    ref = [None]
    if a.log:
        fh = open(a.log, "a", encoding="utf-8", buffering=1); sys.stdout = Espiao(fh, ref); sys.stderr = Espiao(fh, ref)
    prog = ref[0] = Progresso(a.pasta, fases(a.grupo)); tmp = tempfile.mkdtemp(prefix="tmp_", dir=a.pasta)
    try:
        achar_ffmpeg()
        r = separar(a.entrada, a.pasta, a.vozes, a.grupo, a.ref, a.modo, prog, tmp)
        shutil.rmtree(tmp, ignore_errors=True); print(json.dumps(r, ensure_ascii=False)); prog.fim("ok")
    except Exception as e:
        import traceback; traceback.print_exc(); shutil.rmtree(tmp, ignore_errors=True)
        prog.fim("erro", " ".join(str(e).replace('"', "'").replace("\\", "/").split())[-250:]); sys.exit(1)


if __name__ == "__main__":
    main()
