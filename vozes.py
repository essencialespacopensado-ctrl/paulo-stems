# -*- coding: utf-8 -*-
"""PAULO STEMS - botao 03 SEPARAR NAIPES (v4.0). O motor fica em naipes_ia.py.
O motor anterior continua guardado em vozes_antigo.py."""
import os, sys, traceback


def __getattr__(nome):                       # outros scripts que usavam funcoes daqui continuam funcionando
    if nome.startswith("__"): raise AttributeError(nome)
    import importlib
    return getattr(importlib.import_module("vozes_antigo"), nome)


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import naipes_ia
        naipes_ia.main()
    except Exception:
        if len(sys.argv) > 2:                # o painel mostra o crash.txt
            os.makedirs(sys.argv[2], exist_ok=True)
            with open(os.path.join(sys.argv[2], "crash.txt"), "w", encoding="utf-8") as f: f.write(traceback.format_exc())
        raise
