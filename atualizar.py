# -*- coding: utf-8 -*-
"""Atualiza o botao 03 do PAULO STEMS que ja esta instalado. Guarda copia de tudo antes; nao apaga nada."""
import os, sys, shutil, time
ORIG = os.path.dirname(os.path.abspath(__file__))
DEST = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.environ["APPDATA"], "REAPER", "Scripts", "PauloStems")

FUNC = '''-- solos marcados com regioes (SOPRANO, CONTRALTO, TENOR...) viram referencia de timbre
local function refs_naipes(job)
  local nomes = { SOPRANO=1, MEZZO=1, CONTRALTO=1, TENOR=1, BARITONO=1, BAIXO=1 }
  local pos, len = reaper.GetMediaItemInfo_Value(job.it, "D_POSITION"), reaper.GetMediaItemInfo_Value(job.it, "D_LENGTH")
  local offs, rate = reaper.GetMediaItemTakeInfo_Value(job.tk, "D_STARTOFFS"), reaper.GetMediaItemTakeInfo_Value(job.tk, "D_PLAYRATE")
  local s, i, ach = "", 0, {}
  local function n3(v) return (string.format("%.3f", v):gsub(",", ".")) end
  while true do
    local r, reg, a, b, nome = reaper.EnumProjectMarkers(i); if r == 0 then break end
    i = i + 1
    local n = (nome or ""):upper():gsub("Í", "I"):gsub("í", "I"):gsub("^%s+", ""):gsub("%s+$", "")
    if reg and nomes[n:match("^(%a+)") or ""] and n:match("^%a+%s*%d*$") then
      a, b = math.max(a, pos), math.min(b, pos + len)
      if b - a >= 1 then
        s = s .. ' --ref "' .. n .. "=" .. n3(offs + (a - pos) * rate) .. "-" .. n3(offs + (b - pos) * rate) .. '"'
        ach[#ach + 1] = n
      end
    end
  end
  if #ach > 0 then job.ctx.log("solos de referencia: " .. table.concat(ach, ", ")) end
  return s
end

'''
A1 = "local function passo_naipes(job)"
A2 = "' --vozes ' .. job.nvozes .."
A3 = "      return true\n    end\n  end\n  return false\nend\n"


def remendar(s):
    """So acrescenta. Se o arquivo estiver diferente do esperado, devolve None e nada e mudado."""
    nl = "\r\n" if "\r\n" in s else "\n"; s = s.replace("\r\n", "\n")
    if "refs_naipes" in s: return s.replace("\n", nl), "ja estava"
    if s.count(A1) != 1 or s.count(A2) != 1: return None, "diferente"
    s = s.replace(A2, "' --vozes ' .. job.nvozes .. refs_naipes(job) ..").replace(A1, FUNC + A1)
    i = s.index(A1); f = '      for _, n in ipairs(lista) do c.log("  " .. n.nome .. "  " .. n.faixa) end\n'
    if s.count(f) == 1 and s.index(f) > i:
        s = s.replace(f, f + '      local av = info:match(\'"aviso"%s*:%s*"(.-)"\'); if av and av ~= "" then c.log("aviso: " .. av) end\n')
    return s.replace("\n", nl), "ok"


def gravar(p, dados):
    with open(p + ".novo", "wb") as f: f.write(dados)
    os.replace(p + ".novo", p)


def main():
    painel, est, voz = [os.path.join(DEST, n) for n in ("PauloStems_Painel.lua", "PauloStems_Estudio.lua", "vozes.py")]
    if not all(os.path.isfile(p) for p in (painel, est, voz)):
        print("Nao achei o PAULO STEMS instalado em", DEST); return 1
    bk = os.path.join(DEST, "backup_" + time.strftime("%Y%m%d_%H%M%S")); os.makedirs(bk)
    for n in ("PauloStems_Painel.lua", "PauloStems_Estudio.lua", "vozes.py", "naipes_ia.py"):
        if os.path.isfile(os.path.join(DEST, n)): shutil.copy2(os.path.join(DEST, n), bk)
    print("Copia de seguranca:", bk)
    antigo = os.path.join(DEST, "vozes_antigo.py")
    if "naipes_ia" not in open(voz, encoding="utf-8", errors="replace").read() and not os.path.exists(antigo):
        shutil.copy2(voz, antigo)
    for n in ("timbre.pt", "naipes_ia.py", "vozes.py"):
        gravar(os.path.join(DEST, n), open(os.path.join(ORIG, n), "rb").read())
    s = open(est, "rb").read().decode("utf-8"); novo, como = remendar(s)
    if novo is None: print("Botao 03 atualizado. A leitura dos solos por regiao NAO entrou: o Estudio.lua esta diferente do esperado.")
    else:
        if como == "ok": gravar(est, novo.encode("utf-8"))
        print("Botao 03 atualizado, com leitura dos solos por regiao.")
    sys.path.insert(0, DEST)
    try:
        import naipes_ia, audio_separator, librosa, soundfile, scipy  # noqa: F401
        naipes_ia.achar_ffmpeg(); naipes_ia.Timbre()
        print("IA: OK  |  FFmpeg:", "OK" if shutil.which("ffmpeg") else "NAO ACHEI")
        for m in (naipes_ia.M_CORAL, naipes_ia.M_LEAD):
            d = naipes_ia.pasta_modelo(m); print("Modelo", m[:34], "->", "ja baixado" if os.path.isfile(os.path.join(d, m)) else "vai baixar no 1o uso", "em", d)
    except Exception as e:
        print("ATENCAO, a IA nao abriu:", e); return 1
    print("PRONTO: abra o PAULO STEMS e use o botao 03."); return 0


if __name__ == "__main__":
    sys.exit(main())
