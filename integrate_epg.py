#!/usr/bin/env python3
"""Build the EPG-enabled M3U without changing or dropping source channels."""
import difflib
import html
import re
import unicodedata
from pathlib import Path
import xml.etree.ElementTree as ET

SOURCE = Path("TV_Mas_Kino.m3u")
GUIDE = Path("guide.xml")
OUTPUT = Path("TV_Mas_Kino_EPG.m3u")
EPG_URL = "https://raw.githubusercontent.com/herdelarmi-art/lives-iptv/main/guide.xml"

def normalize(value):
    value = html.unescape(value or "")
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower()
    value = re.sub(r"\b(canal|hd|fhd|uhd|4k|sd|mexico|nacional|tv|television)\b", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())

def load_guide():
    root = ET.parse(GUIDE).getroot()
    channels = []
    for channel in root.findall("channel"):
        channel_id = channel.get("id", "").strip()
        names = [node.text or "" for node in channel.findall("display-name")]
        if channel_id:
            for name in names:
                key = normalize(name)
                if key:
                    channels.append((key, channel_id, name))
    return channels

def main():
    if not SOURCE.is_file() or not GUIDE.is_file():
        raise SystemExit("Faltan TV_Mas_Kino.m3u o guide.xml")
    source_text = SOURCE.read_text(encoding="utf-8-sig")
    guide_channels = load_guide()
    guide_keys = list(dict.fromkeys(item[0] for item in guide_channels))
    key_to_ids = {}
    for key, channel_id, _ in guide_channels:
        key_to_ids.setdefault(key, set()).add(channel_id)

    lines = source_text.splitlines()
    if not lines or not lines[0].startswith("#EXTM3U"):
        raise SystemExit("La lista de origen no tiene cabecera #EXTM3U")

    header = lines[0]
    if re.search(r'\burl-tvg="[^"]*"', header):
        header = re.sub(r'\burl-tvg="[^"]*"', f'url-tvg="{EPG_URL}"', header, count=1)
    else:
        header = header.rstrip() + f' url-tvg="{EPG_URL}"'
    lines[0] = header

    added = 0
    kept = 0
    for index, line in enumerate(lines):
        if not line.startswith("#EXTINF:") or "tvg-id=" in line:
            if line.startswith("#EXTINF:") and "tvg-id=" in line:
                kept += 1
            continue
        match = re.match(r"^(#EXTINF:[^,]*)(,.*)$", line)
        if not match:
            continue
        metadata, title = match.groups()
        tvg_name = re.search(r'tvg-name="([^"]*)"', metadata)
        display_name = (tvg_name.group(1) if tvg_name else title[1:]).strip()
        key = normalize(display_name)
        if not key:
            continue

        ranked = sorted(
            ((difflib.SequenceMatcher(None, key, candidate).ratio(), candidate)
             for candidate in guide_keys),
            reverse=True,
        )
        if not ranked:
            continue
        best_score, best_key = ranked[0]
        second_score = ranked[1][0] if len(ranked) > 1 else 0.0
        ids = key_to_ids.get(best_key, set())
        # Conservative matching: only close name matches with a clear margin
        # and a single XMLTV ID are assigned automatically.
        if best_score >= 0.94 and best_score - second_score >= 0.08 and len(ids) == 1:
            channel_id = next(iter(ids))
            lines[index] = metadata + f' tvg-id="{channel_id}"' + title
            added += 1

    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    output_text = OUTPUT.read_text(encoding="utf-8")
    if output_text.count("#EXTINF:") != source_text.count("#EXTINF:"):
        raise SystemExit("Validación fallida: cambió el número de canales")
    if 'url-tvg="' + EPG_URL + '"' not in output_text.splitlines()[0]:
        raise SystemExit("Validación fallida: falta la URL de la guía en la cabecera")
    if 'tvg-name="Panico (576p)"' in output_text and 'tvg-id="Panico.mx@SD"' not in output_text:
        raise SystemExit("Validación fallida: se perdió el tvg-id de Pánico")
    print(f"Canales conservados: {output_text.count('#EXTINF:')}")
    print(f"tvg-id existentes conservados: {kept}")
    print(f"tvg-id añadidos por coincidencia segura: {added}")
    print(f"Lista generada: {OUTPUT}")

if __name__ == "__main__":
    main()
