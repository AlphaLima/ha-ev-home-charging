"""Baut custom_components/ev_home_charging/www/i18n/<sprache>.json aus tools/i18n_src/<sprache>.txt.

Zeilen: ``Nummer|Übersetzung`` (Nummer = Position in tools/keys.json, erzeugt von tools/build_keys.py).
python tools/build_i18n.py [sprache ...]   (ohne Angabe alle)
"""
import json, pathlib, re, sys
root = pathlib.Path(__file__).resolve().parent.parent
keys = json.loads((root / "tools" / "keys.json").read_text(encoding="utf-8"))
out_dir = root / "custom_components" / "ev_home_charging" / "www" / "i18n"
out_dir.mkdir(parents=True, exist_ok=True)
ph = re.compile(r"\{\d\}")
SEP = " ,·"   # führende/abschließende Trennzeichen eines Schlüssels müssen erhalten bleiben
langs = sys.argv[1:] or sorted(p.stem for p in (root / "tools" / "i18n_src").glob("*.txt"))
problems = 0
for lang in langs:
    d, seen = {}, set()
    for n, line in enumerate((root / "tools" / "i18n_src" / f"{lang}.txt").read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip() or line.startswith("#"):
            continue
        k, _, v = line.partition("|")
        i = int(k)
        key = keys[i]
        lead = key[:len(key) - len(key.lstrip(SEP))]
        tail = key[len(key.rstrip(SEP)):]
        v = lead + v.strip(SEP) + tail if (lead or tail) else v.strip()
        if sorted(ph.findall(key)) != sorted(ph.findall(v)):
            print(f"  {lang} Zeile {n}: Platzhalter passen nicht: {key!r} / {v!r}"); problems += 1
        d[key] = v
        seen.add(i)
    missing = [i for i in range(len(keys)) if i not in seen]
    if missing:
        print(f"  {lang}: {len(missing)} fehlen: {missing[:12]}"); problems += 1
    (out_dir / f"{lang}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(langs)} Sprachen, {problems} Probleme")
