#!/usr/bin/env python3
"""Valida cenarios em scenarios/<id>/ (somente leitura). Requer PyYAML.

Uso: python scripts/validate_scenarios.py [scenarios/natal-2026 ...]
Checa estrutura, ids unicos, referencias, regex, pontos e roda as golden answers
com um corretor de referencia (mesmas regras do CONTRACT.md).
"""
import re
import sys
import unicodedata
from pathlib import Path

import yaml

TYPES = {"dashboard", "code", "stacktrace", "log", "chat", "config", "diagram", "note"}
KINDS = {"concept", "evidence", "penalty"}


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", t).strip()


def alt_hit(alt: str, text: str) -> bool:
    if len(alt) >= 2 and alt.startswith("/") and alt.endswith("/"):
        return re.search(alt[1:-1], text) is not None
    return alt in text


def crit_hit(c: dict, answers: dict, opened: set) -> bool:
    if c["kind"] == "evidence":
        return set(c["requires_artifacts_opened"]) <= opened
    qid = c["question_id"]
    text = norm(" ".join(answers.values()) if qid == "*" else answers.get(qid, ""))
    return all(any(alt_hit(a, text) for a in g) for g in c["match"])


def validate(sdir: Path) -> list[str]:
    err: list[str] = []
    meta = yaml.safe_load((sdir / "scenario.yaml").read_text())
    for k in ("id", "title", "summary", "difficulty", "estimated_minutes", "tags", "characters", "glossary"):
        if k not in meta:
            err.append(f"scenario: falta {k}")
    if meta.get("id") != sdir.name:
        err.append("scenario.id difere do diretorio")
    terms = [g["term"] for g in meta.get("glossary", [])]
    if len(terms) != len(set(terms)):
        err.append("glossario com termos duplicados")
    all_art: set[str] = set()
    rids = set()
    totals = []
    for f in sorted((sdir / "rounds").glob("r*.yaml")):
        r = yaml.safe_load(f.read_text())
        p = f.name
        if r["id"] in rids:
            err.append(f"{p}: id de rodada duplicado")
        rids.add(r["id"])
        arts = r["artifacts"]
        aids = [a["id"] for a in arts]
        if len(aids) != len(set(aids)):
            err.append(f"{p}: artefatos duplicados")
        dup = set(aids) & all_art
        if dup:
            err.append(f"{p}: ids de artefato repetidos entre rodadas: {dup}")
        all_art |= set(aids)
        for a in arts:
            if a["type"] not in TYPES:
                err.append(f"{p}:{a['id']}: type invalido")
            if not str(a.get("content", "")).strip():
                err.append(f"{p}:{a['id']}: content vazio")
            if "red_herring" not in a:
                err.append(f"{p}:{a['id']}: falta red_herring")
        qids = [q["id"] for q in r["questions"]]
        crit = r["rubric"]
        cids = [c["id"] for c in crit]
        if len(cids) != len(set(cids)):
            err.append(f"{p}: criterios duplicados")
        mx = 0
        for c in crit:
            if c["kind"] not in KINDS:
                err.append(f"{p}:{c['id']}: kind invalido")
            if c["kind"] == "penalty":
                if c["points"] >= 0:
                    err.append(f"{p}:{c['id']}: penalty precisa de pontos negativos")
            else:
                mx += c["points"]
                if c["points"] <= 0:
                    err.append(f"{p}:{c['id']}: pontos devem ser positivos")
            if c["kind"] == "evidence":
                for a in c["requires_artifacts_opened"]:
                    if a not in aids:
                        err.append(f"{p}:{c['id']}: artefato inexistente {a}")
            else:
                if c["question_id"] != "*" and c["question_id"] not in qids:
                    err.append(f"{p}:{c['id']}: question_id invalido")
                for g in c["match"]:
                    for alt in g:
                        if alt != norm(alt) and not alt.startswith("/"):
                            err.append(f"{p}:{c['id']}: padrao nao normalizado {alt!r}")
                        if alt.startswith("/") and alt.endswith("/"):
                            try:
                                re.compile(alt[1:-1])
                            except re.error as e:
                                err.append(f"{p}:{c['id']}: regex invalida {alt}: {e}")
                            if alt[1:-1] != alt[1:-1].encode("ascii", "ignore").decode():
                                err.append(f"{p}:{c['id']}: regex com acento {alt}")
            for fk in ("feedback_hit", "feedback_miss"):
                if not c.get(fk) and c["kind"] != "evidence":
                    err.append(f"{p}:{c['id']}: falta {fk}")
        totals.append((r["id"], mx))
        if not r["outcome"].get("explanation"):
            err.append(f"{p}: sem explanation")
        gl = {g["label"] for g in r["golden_answers"]}
        if not {"good", "medium", "bad"} <= gl:
            err.append(f"{p}: golden precisa de good/medium/bad")
        for g in r["golden_answers"]:
            for a in g.get("opened_artifacts", []):
                if a not in aids:
                    err.append(f"{p}: golden abre artefato inexistente {a}")
            for q in g["answers"]:
                if q not in qids:
                    err.append(f"{p}: golden com pergunta inexistente {q}")
            opened = set(g.get("opened_artifacts", []))
            hits = {c["id"] for c in crit if crit_hit(c, g["answers"], opened)}
            for h in g["expected_hits"]:
                if h not in hits:
                    err.append(f"{p}: golden {g['label']}: esperava acertar {h}")
            for m in g["expected_misses"]:
                if m in hits:
                    err.append(f"{p}: golden {g['label']}: nao devia acertar {m}")
            score = sum(c["points"] for c in crit if c["id"] in hits)
            print(f"  {p} golden {g['label']:6} pontos={max(score, 0)}/{mx} hits={sorted(hits)}")
    print(f"{sdir.name}: max por rodada {totals}")
    return err


if __name__ == "__main__":
    dirs = [Path(a) for a in sys.argv[1:]] or sorted(Path("scenarios").iterdir())
    bad = 0
    for d in dirs:
        if not d.is_dir():
            continue
        errs = validate(d)
        for e in errs:
            print("ERRO:", e)
        bad += len(errs)
    print("OK" if not bad else f"{bad} erro(s)")
    sys.exit(1 if bad else 0)
