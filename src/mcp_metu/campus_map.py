"""Dual-campus (Ankara & NCC) Classroom Code & Building Finder."""

from __future__ import annotations

import re
from typing import Any

from mcp_metu.profile import Campus, freshness_meta, resolve_campus

ANKARA_MAP_URL = "https://map.metu.edu.tr/"
NCC_MAP_URL = "https://adayogrenci.metu.edu.tr/kuzey-kibris/kampus_harita/"

_ROOM_PREFIX_RE = re.compile(r"^\s*([A-Za-zÇĞİÖŞÜçğıöşü]{1,5})\s*[- ]?\s*(\d{1,4}[A-Za-z]?)\s*$")

_LOCATIONS: dict[Campus, list[dict[str, Any]]] = {
    "ankara": [
        {
            "prefixes": ["MM"],
            "name": "Mühendislik Merkezi (Central Engineering / MM Binası)",
            "zone": "Merkez Mühendislik",
            "ring": "Sarı Ring veya Mor Ring — MM / Fizik durağı",
            "notes": "MM-25, MM-101 vb. derslikler bu binadadır; Zemin (Z) ve üst kat amfileri bulunur.",
        },
        {
            "prefixes": ["BMB", "CENG"],
            "name": "Bilgisayar Mühendisliği Binası (BMB / CENG)",
            "zone": "Mühendislik Bölgesi",
            "ring": "Sarı / Kırmızı Ring — Bilgisayar Müh. / Kütüphane yürüyüş mesafesi",
            "notes": "BMB-1..5 amfileri ve lablar bu binadadır.",
        },
        {
            "prefixes": ["EA", "EB", "EC", "ED", "EE"],
            "name": "Elektrik ve Elektronik Mühendisliği (EA–EE Blokları)",
            "zone": "Mühendislik Bölgesi",
            "ring": "Sarı Ring — EE / Kütüphane durağı",
            "notes": "EA, EB, EC, ED, EE blokları birbirine geçişli koridorlarla bağlıdır.",
        },
        {
            "prefixes": ["U1", "U2", "U3", "U"],
            "name": "Üçlü Amfi (U1, U2, U3)",
            "zone": "Fizik / Fen-Edebiyat",
            "ring": "Sarı Ring — Fizik / Üçlü Amfi durağı",
            "notes": "Büyük ortak matematik/fizik derslerinin yapıldığı amfiler.",
        },
        {
            "prefixes": ["P", "F", "FZ"],
            "name": "Fizik Bölümü (P / F / FZ Derslikleri)",
            "zone": "Fen-Edebiyat Fakültesi",
            "ring": "Sarı Ring — Fizik durağı",
            "notes": "P-1..P-4 amfileri ve Fizik laboratuvarları.",
        },
        {
            "prefixes": ["M"],
            "name": "Matematik Bölümü (M Binası)",
            "zone": "Fen-Edebiyat Fakültesi",
            "ring": "Sarı Ring — Matematik / Kütüphane durağı",
            "notes": "M-13, M-104 vb. matematik derslikleri.",
        },
        {
            "prefixes": ["G"],
            "name": "İktisadi ve İdari Bilimler / B Blok & G Amfisi",
            "zone": "İİBF",
            "ring": "Sarı / Kahverengi Ring — İİBF / Rektörlük durağı",
            "notes": "G-101..G-211 derslikleri ve seminer salonları.",
        },
        {
            "prefixes": ["SFL", "DBE", "HAZ"],
            "name": "Yabancı Diller Yüksekokulu / Hazırlık (SFL / DBE)",
            "zone": "A1 Giriş Yakını",
            "ring": "Sarı / Kahverengi Ring — Hazırlık durağı",
            "notes": "İngilizce Hazırlık ve Modern Diller derslikleri.",
        },
        {
            "prefixes": ["KKM"],
            "name": "Kültür ve Kongre Merkezi (KKM)",
            "zone": "Merkez Kampüs",
            "ring": "Kırmızı / Kahverengi / Gri Ring — KKM durağı",
            "notes": "Kemal Kurdaş Salonu ve konferans salonları.",
        },
        {
            "prefixes": ["LIB", "KUT"],
            "name": "ODTÜ Merkez Kütüphanesi",
            "zone": "Alley / Merkez",
            "ring": "Sarı / Mor Ring — Kütüphane durağı",
            "notes": "Çalışma salonları, rezerv kitaplar ve bilgisayar odaları.",
        },
    ],
    "ncc": [
        {
            "prefixes": ["TZ", "T"],
            "name": "T-Blok (Teaching / Derslikler Binası — Zemin: TZ, 1. Kat: T1, 2. Kat: T2)",
            "zone": "Akademik Merkez (KKK)",
            "ring": "Kalkanlı / Güzelyurt Ring — Akademik Merkez durağı",
            "notes": "TZ-xx zemin kat, T-1xx 1. kat, T-2xx 2. kat derslikleri; T Blok Kantini hemen altındadır.",
        },
        {
            "prefixes": ["SZ", "S"],
            "name": "S-Blok (Sosyal Bilimler & Derslikler — Zemin: SZ)",
            "zone": "Akademik Merkez (KKK)",
            "ring": "Kalkanlı / Güzelyurt Ring — Akademik Merkez durağı",
            "notes": "SZ-xx zemin kat amfileri ve üst kat derslik/ofisleri.",
        },
        {
            "prefixes": ["RZ", "R"],
            "name": "R-Blok (Mühendislik & Akademik Ofisler / Derslikler)",
            "zone": "Akademik Merkez (KKK)",
            "ring": "Kalkanlı / Güzelyurt Ring — Akademik Merkez durağı",
            "notes": "Mühendislik ofisleri, proje odaları ve derslikler.",
        },
        {
            "prefixes": ["SFL", "HAZ"],
            "name": "Yabancı Diller Okulu (SFL / Hazırlık Binası — KKK)",
            "zone": "Hazırlık Bölgesi",
            "ring": "Kalkanlı / Güzelyurt Ring — SFL durağı",
            "notes": "İngilizce Hazırlık sınıfları ve Hazırlık Kantini (Gilanlı LTD).",
        },
        {
            "prefixes": ["LAB", "ELAB", "CLAB"],
            "name": "Mühendislik Laboratuvarları Binası (KKK)",
            "zone": "Akademik Merkez Yanı",
            "ring": "Akademik Merkez durağından 2 dk yürüyüş",
            "notes": "EEE, CNG, MECH, CHME, PHYS ve CHEM laboratuvarları.",
        },
        {
            "prefixes": ["KKM", "KM"],
            "name": "Kültür ve Kongre Merkezi (KKM — KKK)",
            "zone": "Merkez Meydan",
            "ring": "Kampüs Merkez durağı",
            "notes": "Rauf Raif Denktaş Salonu, büyük sınavlar ve etkinlikler.",
        },
        {
            "prefixes": ["LIB", "KUT"],
            "name": "ODTÜ KKK Kütüphanesi",
            "zone": "Akademik Merkez",
            "ring": "Akademik Merkez durağı",
            "notes": "Sessiz çalışma alanları, grup çalışma odaları ve bilgisayar laboratuvarı.",
        },
        {
            "prefixes": ["YURT", "DORM", "EBI"],
            "name": "1., 2., 3. Yurtlar ve EBİ Yurtları (KKK)",
            "zone": "Yurtlar Bölgesi",
            "ring": "Kalkanlı / Güzelyurt Ring — 2. Yurt durağı",
            "notes": "1. Yurt (Break Zone / Noshi), 2. Yurt (Baytu), 3. Yurt (Ertaç Ünverdi) kantinleri ve Macro Market.",
        },
        {
            "prefixes": ["MED", "MEDIKO"],
            "name": "ODTÜ KKK Mediko (Sağlık Merkezi)",
            "zone": "Çarşı / Yurtlar Yakını",
            "ring": "Kampüs Merkez durağı",
            "notes": "Hafta içi 09:00–12:30 ve 13:30–17:00; Dahili Poliklinik: 661-2183, Acil: 1958 / 112.",
        },
    ],
}


def find_campus_location(
    query: str,
    *,
    campus: str | None = None,
) -> dict[str, Any]:
    """Resolve an Ankara or NCC classroom code (e.g. 'MM-25', 'TZ-11', 'SFL 104') or building name."""
    raw = query.strip()
    if not raw:
        raise ValueError("Location or classroom query cannot be empty.")

    resolved: Campus = resolve_campus(campus)
    map_url = NCC_MAP_URL if resolved == "ncc" else ANKARA_MAP_URL
    pool = _LOCATIONS[resolved]

    matches: list[dict[str, Any]] = []
    parsed_room = _ROOM_PREFIX_RE.match(raw)
    if parsed_room:
        prefix = parsed_room.group(1).upper()
        room_num = parsed_room.group(2).upper()
        for loc in pool:
            if prefix in loc["prefixes"]:
                matches.append(
                    {
                        "matched_room": f"{prefix}-{room_num}",
                        "building": loc["name"],
                        "zone": loc["zone"],
                        "ring_tip": loc["ring"],
                        "notes": loc["notes"],
                    }
                )

    if not matches:
        q = raw.lower()
        for loc in pool:
            hay = " ".join([loc["name"], loc["zone"], loc["notes"], *loc["prefixes"]]).lower()
            if q in hay:
                matches.append(
                    {
                        "matched_room": None,
                        "building": loc["name"],
                        "zone": loc["zone"],
                        "ring_tip": loc["ring"],
                        "notes": loc["notes"],
                    }
                )

    return {
        "campus": resolved,
        "query": raw,
        "count": len(matches),
        "matches": matches,
        "map_url": map_url,
        "_meta": freshness_meta(map_url, campus=resolved),
    }
