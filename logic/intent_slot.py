import importlib.util
import re
import sys
from datetime import datetime

from .data_kereta import ALIASES_BY_LENGTH, FOLDER, HUB, ALIAS_MAP, KB, display_name
from .fuzzy_stasiun import DEFAULT_THRESHOLD, correct_stations

DIGIT_WORDS = ["nol", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh",
              "delapan", "sembilan", "sepuluh", "sebelas"]


def number_to_words(n):
    n = int(n)
    if n < 12:
        return DIGIT_WORDS[n]
    if n < 20:
        return f"{DIGIT_WORDS[n - 10]} belas"
    if n < 100:
        p, s = divmod(n, 10)
        return f"{DIGIT_WORDS[p]} puluh" + (f" {number_to_words(s)}" if s else "")
    if n < 200:
        return "seratus" + (f" {number_to_words(n - 100)}" if n > 100 else "")
    if n < 1000:
        p, s = divmod(n, 100)
        return f"{DIGIT_WORDS[p]} ratus" + (f" {number_to_words(s)}" if s else "")
    if n < 2000:
        return "seribu" + (f" {number_to_words(n - 1000)}" if n > 1000 else "")
    p, s = divmod(n, 1000)
    return f"{number_to_words(p)} ribu" + (f" {number_to_words(s)}" if s else "")


def _fallback_normalize(text):
    t = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    t = re.sub(r"\b\d+\b", lambda m: number_to_words(int(m.group())), t)
    return re.sub(r"\s+", " ", t).strip()


def _load_normalizer():
    # normalizer.py Orang 4 ada di sebelah salinan logic O4, atau di dataset_experiment pada repo utama.
    # Dimuat lewat path file supaya sys.path tidak berubah dan paket asr/logic milik O4 tidak ikut terbaca.
    for path in (FOLDER.parent / "normalizer.py", FOLDER.parent / "dataset_experiment" / "normalizer.py"):
        if path.exists():
            spec = importlib.util.spec_from_file_location("normalizer_orang4", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module.normalize_text, str(path)
    return _fallback_normalize, "cadangan internal (normalizer.py Orang 4 tidak ditemukan)"


normalize_text, NORMALIZER_SOURCE = _load_normalizer()

MODES = {"mrt", "lrt", "krl", "jabodebek"}
BOOKING_WORDS = {"pesan", "pesankan", "beli", "booking"}
ROUTE_WORDS = {"rute", "transit", "transitnya", "tarif", "tarifnya", "naik", "turun", "lama", "transfer"}
CLAUSE_SEPARATORS = ["dan setelah itu", "lalu", "terus", "dan kalau"]
MODE_LABELS = {"mrt": "MRT", "lrt": "LRT", "krl": "KRL", "ka_bandara": "KA Bandara", "jalan kaki": "jalan kaki"}
# salah tulis Whisper saat pakai prompt (error analysis); hanya untuk jalur app, bukan evaluasi
APP_ALIASES = {"ticket": "tiket", "kris": "qris"}
ANSWER_MAX = 600  # batas teks endpoint /tts di server ASR
ANSWER_MORE = "Rincian lainnya ada di layar."
SCHEDULE = KB["jadwal_ka_bandara"]


UNIT = "satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan"
NUMBER_RE = rf"(?:(?:{UNIT}) (?:belas|puluh(?: (?:{UNIT}))?|ratus)|sepuluh|sebelas|seratus|{UNIT}|nol)"
TIME_DIGITS = re.compile(r"\b(?:jam|pukul) (\d{1,2})(?:[.:](\d{2}))?\b(?: (pagi|siang|sore|malam)\b)?", re.IGNORECASE)


def words_to_number(words):
    total = current = 0
    for w in words:
        if w == "seratus":
            total += 100
        elif w == "ratus":
            total, current = total + current * 100, 0
        elif w == "puluh":
            current *= 10
        elif w == "belas":
            current += 10
        else:
            current += DIGIT_WORDS.index(w)
    return total + current


def _time_digits(m):
    # "jam 19.00" diubah jadi "jam tujuh malam" sebelum normalizer, supaya jam 24 tidak terbaca jam 07
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if hour > 23 or minute > 59:
        return m.group(0)
    h12 = hour % 12 or 12
    if minute == 30:
        words = f"setengah {number_to_words(h12 % 12 + 1)}"
    elif minute:
        words = f"{number_to_words(h12)} lewat {number_to_words(minute)}"
    else:
        words = number_to_words(h12)
    if 0 < hour <= 12:
        return f"jam {words} {m.group(3).lower()}" if m.group(3) else f"jam {words}"
    # format 24 jam sudah pasti, jadi "sore"/"malam" yang ikut diucapkan tidak ditulis dua kali
    period = "pagi" if hour < 11 else "siang" if hour < 15 else "sore" if hour < 19 else "malam"
    return f"jam {words} {period}"


def normalize(text, threshold=DEFAULT_THRESHOLD, aliases=True):
    t = normalize_text(TIME_DIGITS.sub(_time_digits, text or ""))
    if aliases:
        for heard, word in APP_ALIASES.items():
            t = re.sub(rf"\b{heard}\b", word, t)
    t, corrections = correct_stations(t, threshold)
    return t.replace("kereta bandara", "kereta_bandara"), corrections


def split_clauses(t):
    pattern = "|".join(re.escape(p) for p in CLAUSE_SEPARATORS)
    # "dan" sebelum kata pesan/beli membuka permintaan baru, misalnya "... ke blok m dan pesan satu tiket ..."
    booking = "|".join(sorted(BOOKING_WORDS))
    pattern += rf"|dan(?= (?:(?:tolong|sekalian|juga|mau|saya) )*(?:{booking})\b)"
    return [b.strip() for b in re.split(rf"\b(?:{pattern})\b", t) if b.strip()]


def find_stations(t):
    result, padded = [], f" {t} "
    for alias in ALIASES_BY_LENGTH:
        while f" {alias} " in padded:
            i = padded.index(f" {alias} ")
            before = [w for w in padded[:i].split() if w not in MODES and w != "#"]
            words = before[-1] if before else ""
            role = {"dari": "asal", "ke": "tujuan", "di": "lokasi"}.get(words, "lain")
            result.append((i, ALIAS_MAP[alias], role))
            padded = padded[:i] + " #" * len(alias.split()) + " " + padded[i + len(alias) + 2:]
    return [(n, p) for _, n, p in sorted(result)]


def find_time(t):
    if "paling pagi" in t or "pertama" in t.split():
        return "paling_pagi"
    if "terakhir" in t.split() or "paling malam" in t:
        return "terakhir"
    m = re.search(rf"\bjam (setengah )?({NUMBER_RE})\b(?: lewat ({NUMBER_RE})\b)?(?: (pagi|siang|sore|malam)\b)?", t)
    if not m:
        return None
    spoken = words_to_number(m.group(2).split())
    if spoken > 23 or (m.group(1) and spoken == 0):
        return None
    time, minute = spoken, 0
    if m.group(1):
        time, minute = time - 1, 30
    elif m.group(3) and words_to_number(m.group(3).split()) < 60:
        minute = words_to_number(m.group(3).split())
    period = m.group(4)
    if spoken == 0 or spoken > 12:
        pass  # sudah format 24 jam, pagi/siang/sore/malam tidak mengubah apa-apa
    elif period in ("pagi", "malam") and time == 12:
        time = 0
    elif period == "siang" and time < 11:
        time += 12
    elif period in ("sore", "malam") and time < 12 and not (period == "malam" and time < 6):
        time += 12
    elif period is None and time < 5:
        time += 12
    return f"{time:02d}:{minute:02d}"


def find_count(t):
    m = re.search(rf"\b({NUMBER_RE}) (tiket|orang)\b", t)
    if m:
        return words_to_number(m.group(1).split())
    return 1 if re.search(r"\btiket\b", t) else None


def detect_intent(t, stations):
    words = set(t.split())
    if words & BOOKING_WORDS and "tiket" in words:
        return "pesan_tiket"
    if "kereta_bandara" in words and ("berapa" in words or "ada" in words):
        return "tanya_jadwal"
    if words & ROUTE_WORDS or words & MODES or stations:
        return "tanya_rute"
    return None


def match_faq(t, intent):
    skip = {"tanya_rute": {"F04"}, "tanya_jadwal": {"F05"}, "pesan_tiket": {"F05"}}.get(intent, set())
    return [f["id"] for f in KB["faq"]
            if f["id"] not in skip and any(re.search(rf"\b{k}\b", t) for k in f["kata_kunci"])]


def next_airport_train(time, after=False, now=None, trips=None):
    trips = trips or SCHEDULE["perjalanan"]
    if time == "paling_pagi":
        return trips[0]
    if time == "terakhir":
        return trips[-1]
    if time is None:
        time, after = (now or datetime.now()).strftime("%H:%M"), True
    for k in trips:
        if k["berangkat"] > time or (k["berangkat"] == time and not after):
            return k
    return None


def in_hub(name):
    return name in HUB or name in {"dukuh atas", "bni city", "sudirman", "dukuh atas bni"}


def find_routes(origin, destination, mode, t):
    if "transfer" in t.split() and {"mrt", "lrt"} <= set(t.split()):
        return [r for r in KB["rute"] if r["id"] == "R17"]
    if not destination:
        return []
    matches = [r for r in KB["rute"]
             if (r["tujuan"] == destination or destination in r.get("alias_tujuan", []))
             and (r["asal"] == origin or (in_hub(origin) and in_hub(r["asal"])))]
    if mode:
        selected = [r for r in matches if set(r["moda"]) & mode]
        matches = selected or matches
    return matches


def rupiah(n):
    return "Gratis" if n == 0 else "Rp" + f"{n:,}".replace(",", ".")


def rupiah_words(n):
    return "gratis" if n == 0 else f"{number_to_words(n)} rupiah"


def time_label(hhmm):
    return hhmm.replace(":", ".")


def time_words(hhmm):
    time, minute = map(int, hhmm.split(":"))
    period = "pagi" if time < 11 else "siang" if time < 15 else "sore" if time < 19 else "malam"
    hour12 = time % 12 or 12
    if minute == 0:
        return f"pukul {number_to_words(hour12)} {period}"
    if minute == 30:
        return f"pukul setengah {number_to_words(hour12 % 12 + 1)} {period}"
    return f"pukul {number_to_words(hour12)} lewat {number_to_words(minute)} {period}"


def direction_label(direction):
    return " atau ".join(display_name(a) for a in direction.split(" atau "))


def total_duration(r):
    walk = r["jalan_kaki_menit"] if r["moda"] != ["jalan kaki"] else 0
    return r["durasi_menit"] + walk


def route_item(r):
    steps = r["langkah"]
    if r["moda"] == ["jalan kaki"]:
        stops = [[display_name(r["asal"]), f"Jalan kaki sekitar {r['jalan_kaki_menit']} menit"],
                 [display_name(r["tujuan"]), "Sampai di tujuan"]]
        detail = "Jalan kaki"
    else:
        stops = []
        for i, l in enumerate(steps):
            mode = MODE_LABELS[l["moda"]]
            instruction = (f"Naik {mode} arah {direction_label(l['arah'])}" if i == 0
                         else f"Pindah ke {mode} arah {direction_label(l['arah'])}")
            if i == 0 and r["jalan_kaki_menit"]:
                instruction = f"Jalan kaki {r['jalan_kaki_menit']} menit ke sini, lalu {instruction[0].lower()}{instruction[1:]}"
            stops.append([display_name(l["naik"]), instruction])
        stops.append([display_name(steps[-1]["turun"]), "Turun di tujuan"])
        detail = f"{len(r['transit'])} transit" if r["transit"] else "Langsung"
    return {
        "type": "route",
        "kind": "Rute " + " + ".join(MODE_LABELS[m] for m in r["moda"]) if r["moda"] != ["jalan kaki"] else "Jalan kaki",
        "from": display_name(r["asal"]),
        "to": display_name(r["tujuan"]),
        "detail": detail,
        "stops": stops,
        "fare": rupiah(r["tarif"]),
        "id": r["id"],
        "durasi": f"±{total_duration(r)} menit",
    }


def route_sentence(r, spoken_destination=None):
    if r["moda"] == ["jalan kaki"]:
        return r["catatan"]
    parts = []
    for i, l in enumerate(r["langkah"]):
        mode = MODE_LABELS[l["moda"]]
        if i == 0:
            parts.append(f"naik {mode} dari {display_name(l['naik'])} arah {direction_label(l['arah'])}")
        else:
            parts.append(f"transit di {display_name(l['naik'])} lalu pindah ke {mode} arah {direction_label(l['arah'])}")
    parts.append(f"turun di {display_name(r['langkah'][-1]['turun'])}")
    start = (f"jalan kaki sekitar {number_to_words(r['jalan_kaki_menit'])} menit ke Stasiun "
            f"{display_name(r['langkah'][0]['naik'])}, lalu ") if r["jalan_kaki_menit"] else ""
    text = (f"Untuk ke {display_name(r['tujuan'])}, {start}{', '.join(parts)}. "
            f"Perkiraan waktu {number_to_words(total_duration(r))} menit, tarif simulasi {rupiah_words(r['tarif'])}.")
    if spoken_destination and spoken_destination != r["tujuan"]:
        text += " " + r["catatan"]
    return text


def ticket_item(k, origin, count):
    return {
        "type": "ticket",
        "kind": "Tiket KA Bandara",
        "from": display_name(origin),
        "to": display_name(SCHEDULE["tujuan"]),
        "detail": f"{count} penumpang",
        "departure": time_label(k["berangkat"]),
        "total": rupiah(count * SCHEDULE["tarif_per_orang"]),
        "kode": k["kode"],
        "tiba": time_label(k["tiba"]),
    }


def schedule_item(k):
    return {
        "type": "route",
        "kind": "Jadwal KA Bandara",
        "from": display_name(SCHEDULE["asal"]),
        "to": display_name(SCHEDULE["tujuan"]),
        "detail": "Langsung",
        "stops": [[display_name(SCHEDULE["asal"]), f"Berangkat {time_label(k['berangkat'])} ({k['kode']})"],
                  [display_name(SCHEDULE["tujuan"]), f"Tiba {time_label(k['tiba'])}"]],
        "fare": rupiah(SCHEDULE["tarif_per_orang"]),
        "kode": k["kode"],
    }


def process_clause(t, context, now=None):
    found = find_stations(t)
    intent = detect_intent(t, found)
    origin = next((n for n, p in found if p in ("asal", "lokasi")), None)
    destination = next((n for n, p in found if p == "tujuan"), None)
    words = t.split()
    slot = {"asal": origin, "tujuan": destination, "jumlah": None, "jam": None}
    sentences, item = [], []

    if intent in ("pesan_tiket", "tanya_jadwal"):
        time = find_time(t)
        slot["jam"] = time
        if intent == "pesan_tiket":
            slot["jumlah"] = find_count(t)
        if origin == SCHEDULE["tujuan"]:
            back = SCHEDULE["perjalanan_dari_bandara"]
            k = next_airport_train(time, "setelah" in words, now, back)
            if intent == "pesan_tiket":
                sentences.append("Maaf, kiosk ini hanya menjual tiket KA Bandara dari BNI City.")
            elif k:
                sentences.append(f"Kereta bandara dari Soekarno Hatta ke {display_name(SCHEDULE['asal'])} "
                               f"berangkat {time_words(k['berangkat'])} dan tiba {time_words(k['tiba'])}.")
            else:
                sentences.append(f"Kereta bandara terakhir dari Soekarno Hatta berangkat {time_words(back[-1]['berangkat'])}.")
        else:
            k = next_airport_train(time, after="setelah" in words, now=now)
            if k and time and ":" in time and k["berangkat"] != time and "setelah" not in words:
                sentences.append(f"Tidak ada keberangkatan tepat {time_words(time)}, "
                               f"jadi saya pilih kereta berikutnya {time_words(k['berangkat'])}.")
            if not k:
                last = SCHEDULE["perjalanan"][-1]
                sentences.append(f"Tidak ada kereta bandara setelah {time_words(time)}. "
                               f"Kereta terakhir berangkat {time_words(last['berangkat'])}.")
            elif intent == "tanya_jadwal":
                sentences.append(f"Kereta bandara dari {display_name(SCHEDULE['asal'])} berangkat {time_words(k['berangkat'])} "
                               f"dan tiba di Soekarno Hatta {time_words(k['tiba'])}. "
                               f"Tarif simulasi {rupiah_words(SCHEDULE['tarif_per_orang'])} per orang.")
                item.append(schedule_item(k))
            else:
                n = slot["jumlah"] or 1
                if n > SCHEDULE["maks_tiket_per_transaksi"]:
                    sentences.append(f"Maaf, satu transaksi paling banyak {number_to_words(SCHEDULE['maks_tiket_per_transaksi'])} tiket.")
                elif n > k["kursi_tersedia"]:
                    sentences.append(f"Maaf, kursi kereta {time_words(k['berangkat'])} tinggal {number_to_words(k['kursi_tersedia'])}.")
                else:
                    sentences.append(f"Ringkasan simulasi {number_to_words(n)} tiket KA Bandara dari {display_name(SCHEDULE['asal'])} "
                                   f"ke Soekarno Hatta, berangkat {time_words(k['berangkat'])}. "
                                   f"Total {rupiah_words(n * SCHEDULE['tarif_per_orang'])}. Kode QR simulasi ada di layar.")
                    item.append(ticket_item(k, SCHEDULE["asal"], n))
        if "qris" in words:
            slot["bayar"] = "qris"

    elif intent == "tanya_rute":
        slot["asal"] = origin or context.get("asal")
        mode = set(words) & {"mrt", "lrt", "krl"}
        routes = find_routes(slot["asal"] or KB["hub"]["nama"], destination, mode, t)
        if routes:
            for r in routes:
                sentences.append(route_sentence(r, destination))
                item.append(route_item(r))
            if len(routes) > 1 and "cepat" in words:
                fastest = min(routes, key=total_duration)
                sentences.append(f"Yang lebih cepat adalah {route_item(fastest)['kind']}, "
                               f"sekitar {number_to_words(total_duration(fastest))} menit.")
        elif destination:
            sentences.append(f"Maaf, rute ke {display_name(destination)} belum ada di data simulasi kiosk.")
        else:
            sentences.append("Maaf, stasiun tujuannya belum tertangkap. Coba sebutkan nama stasiun tujuan.")

    context["asal"] = slot["asal"] or context.get("asal")
    frame = {"klausa": t, "intent": intent, "slot": slot, "faq": match_faq(t, intent)}
    return frame, sentences, item


def analyze(text, threshold=DEFAULT_THRESHOLD, now=None, aliases=False):
    return respond(text, threshold, now, aliases)["nlu"]


def fit_answer(groups, limit=ANSWER_MAX):
    sentences = [s for g in groups for s in g]
    text = " ".join(sentences)
    if len(text) <= limit:
        return text
    # kalimat pertama tiap pertanyaan didahulukan, sisanya masuk selama muat
    budget = limit - len(ANSWER_MORE) - 1
    order = [(i, 0) for i, g in enumerate(groups) if g]
    order += [(i, j) for i, g in enumerate(groups) for j in range(1, len(g))]
    keep, used = set(), 0
    for i, j in order:
        extra = len(groups[i][j]) + (1 if keep else 0)
        if used + extra <= budget:
            keep.add((i, j))
            used += extra
    chosen = [s for i, g in enumerate(groups) for j, s in enumerate(g) if (i, j) in keep]
    if not chosen:
        chosen = [sentences[0][:budget].rsplit(" ", 1)[0]]
    return " ".join(chosen + [ANSWER_MORE])


def respond(text, threshold=DEFAULT_THRESHOLD, now=None, aliases=True):
    t, corrections = normalize(text, threshold, aliases)
    context, frames, groups, results = {}, [], [], []
    for clause in split_clauses(t):
        frame, k, item = process_clause(clause, context, now)
        frames.append(frame)
        groups.append(k)
        results += item
    answered = {"F07"} if any(r.get("id") == "R17" for r in results) else set()
    used_faqs = []
    for f in frames:
        for fid in f["faq"]:
            if fid not in used_faqs and fid not in answered:
                used_faqs.append(fid)
    groups += [[f["jawaban"]] for f in KB["faq"] if f["id"] in used_faqs]
    if not any(groups):
        groups = [["Maaf, saya belum mengerti permintaannya. Coba sebutkan stasiun tujuan "
                   "atau jam keberangkatan kereta bandara."]]
    return {
        "answer": fit_answer(groups),
        "results": results,
        "nlu": {"teks_normal": t.replace("kereta_bandara", "kereta bandara"),
                "koreksi": corrections, "frames": frames},
    }


SLOT_KEYS = ("asal", "tujuan", "jumlah", "jam")


def process_query(text, use_fuzzy=True):
    # kontrak O1/O4: "slots" = slot intent pertama; "frames" = slot tiap intent (multi-intent)
    nlu = analyze(text, DEFAULT_THRESHOLD if use_fuzzy else None)
    frames = [{"intent": f["intent"], **{k: f["slot"][k] for k in SLOT_KEYS}} for f in nlu["frames"]]
    return {
        "corrected_text": nlu["teks_normal"],
        "intents": [f["intent"] for f in frames],
        "slots": {k: frames[0][k] for k in SLOT_KEYS} if frames else dict.fromkeys(SLOT_KEYS),
        "frames": frames,
    }


if __name__ == "__main__":
    import json
    text = " ".join(sys.argv[1:]) or "Dari Dukuh Atas mau ke Bogor naik KRL, transit di mana dan tarifnya berapa?"
    print(json.dumps(respond(text), ensure_ascii=False, indent=2))
