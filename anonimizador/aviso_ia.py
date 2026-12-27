"""Instrucciones para la IA y bloqueo en Claude Code, con las rutas reales de las carpetas seguras."""
import json
import re
import shutil
import sys
from pathlib import Path

from .boveda import _escribir


class ErrorAviso(Exception):
    pass


def ruta_ajustes():
    return Path.home() / ".claude" / "settings.json"


def instrucciones(bovedas, destinos):
    lista = "\n".join(f"- {b['ruta']}" for b in bovedas) or "- [RUTA DE TU CARPETA SEGURA]"
    return ("No leas, listes, busques, copies ni modifiques nada dentro de estas carpetas, ni en sus subcarpetas:\n" + lista +
            "\n\nNo uses scripts ni comandos para llegar a su contenido.\n"
            "Si una tarea parece necesitar una de esas carpetas, detente y pregúntame.\n"
            "Trabaja solo con estas carpetas:\n" + ("\n".join(f"- {d}" for d in destinos) or "- [RUTA DE LA CARPETA CON LAS COPIAS]"))


def reglas(bovedas):
    """Read(//c/Users/…/**) y Edit(…). Los símbolos especiales se cambian por ?, que vale por un carácter."""
    sal = []
    for b in bovedas:
        r = b["ruta"].replace("\\", "/")
        r = re.sub(r"^([A-Za-z]):", lambda m: "/" + m.group(1).lower(), r)
        r = "//" + re.sub(r"[()\[\]{}*!#]", "?", r.lstrip("/")) + "/**"
        sal += [f"Read({r})", f"Edit({r})"]
    return sal


def _leer():
    p = ruta_ajustes()
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text("utf-8-sig") or "{}")
        if isinstance(d, dict) and isinstance(d.get("permissions", {}), dict) and isinstance(d.get("permissions", {}).get("deny", []), list):
            return d
    except ValueError:
        pass
    raise ErrorAviso("El archivo de ajustes de Claude Code tiene un formato que no reconozco. No lo he tocado: copia la regla y añádela a mano.")


def estado(bovedas, destinos):
    rs = reglas(bovedas)
    try:
        puestas, error = set(_leer().get("permissions", {}).get("deny", [])), ""
    except ErrorAviso as e:
        puestas, error = set(), str(e)
    return {"instrucciones": instrucciones(bovedas, destinos), "destinos": destinos, "regla": json.dumps({"permissions": {"deny": rs}}, ensure_ascii=False, indent=2),
            "archivo": str(ruta_ajustes()), "hay_claude_code": ruta_ajustes().parent.is_dir(), "faltan": [r for r in rs if r not in puestas],
            "protegidas": [b["id"] for b in bovedas if all(r in puestas for r in reglas([b]))], "error": error, "windows": sys.platform == "win32"}


def _guardar(d):
    p = ruta_ajustes()
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        shutil.copy2(p, p.with_name("settings.json.copia-anonimizador"))
    _escribir(p.resolve(), (json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def aplicar(bovedas):
    """Añade las reglas que falten sin tocar nada más del archivo."""
    if not bovedas:
        raise ErrorAviso("Todavía no tienes carpetas seguras.")
    d = _leer()
    deny = d.setdefault("permissions", {}).setdefault("deny", [])
    nuevas = [r for r in reglas(bovedas) if r not in deny]
    if nuevas:
        deny += nuevas
        _guardar(d)
    return len(nuevas)


def quitar(bovedas):
    d, rs = _leer(), set(reglas(bovedas))
    deny = d.get("permissions", {}).get("deny", [])
    if rs & set(deny):
        d["permissions"]["deny"] = [r for r in deny if r not in rs]
        _guardar(d)
