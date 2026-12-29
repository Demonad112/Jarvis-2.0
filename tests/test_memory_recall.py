"""Does today's word search find stored facts? The check ADR-013 asks for.

60 made-up facts and 60 questions, 20 each in English, Russian and Uzbek. Values
are stored in English, as save_memory requires. Each question is asked twice:

- the question word for word;
- the keyword a model would pass to recall_memory: the topic word of the
  question, in English as the system prompt asks for tool parameters.

The keywords come from the wording of the question, not of the stored fact, and
neither was changed after the first run. A hit means the fact is among the 8
lines recall_memory returns. The rates are written into ADR-013.
"""

import json

from memory import memory_manager

# (language, category, key, stored value, question, keyword)
CASES = [
    ("en", "identity", "city", "Lisbon", "Where do I live?", "home town"),
    ("en", "identity", "birthday", "14 March", "When was I born?", "born"),
    ("en", "identity", "job", "freelance web developer", "What do I do for a living?", "occupation"),
    ("en", "preferences", "favorite_drink", "oat flat white, no sugar", "How do I take my coffee?", "coffee"),
    ("en", "preferences", "favorite_food", "mushroom risotto", "What meal do I like most?", "meal"),
    ("en", "preferences", "editor_theme", "dark mode with large font", "What theme do I use in my editor?", "editor theme"),
    ("en", "preferences", "meeting_hours", "only after 11:00", "When can calls be booked with me?", "calls"),
    ("en", "preferences", "invoice_day", "bills clients on the 28th", "Which day do I send invoices?", "invoices"),
    ("en", "projects", "garden_app", "plant watering tracker in Flutter", "What is my plant project built with?", "plant"),
    ("en", "projects", "acme_redesign", "new checkout page for Acme, due in May", "When is the Acme work due?", "Acme"),
    ("en", "projects", "side_book", "writing a cookbook of family recipes", "What book am I working on?", "book"),
    ("en", "relationships", "sister_name", "Ayse", "Who is my sister?", "sister"),
    ("en", "relationships", "accountant", "Mr. Okafor handles the taxes", "Who does my tax return?", "tax"),
    ("en", "relationships", "dog", "beagle called Biscuit", "What is my pet's name?", "pet"),
    ("en", "relationships", "main_client", "Northwind, contact is Priya", "Who do I talk to at Northwind?", "Northwind"),
    ("en", "wishes", "travel_dream", "see the northern lights in Tromso", "Where would I like to travel?", "travel"),
    ("en", "wishes", "next_laptop", "a 14 inch ThinkPad", "Which computer do I want to buy?", "computer"),
    ("en", "notes", "allergy", "cannot eat peanuts", "Is there food that makes me ill?", "allergy"),
    ("en", "notes", "gym_days", "Monday and Thursday evenings", "When do I work out?", "workout"),
    ("en", "notes", "car_service", "inspection due in October", "When does the car need its check-up?", "car"),
    ("ru", "identity", "nationality", "Kazakh", "Кто я по национальности?", "nationality"),
    ("ru", "identity", "languages", "speaks Russian, English and some German", "На каких языках я говорю?", "languages"),
    ("ru", "identity", "company", "registered as sole trader Severin Studio", "Как называется моя фирма?", "company"),
    ("ru", "preferences", "favorite_music", "lo-fi while working", "Что я слушаю за работой?", "music"),
    ("ru", "preferences", "favorite_color", "teal", "Какой у меня любимый цвет?", "color"),
    ("ru", "preferences", "wake_time", "gets up at 6:30", "Во сколько я встаю?", "wake up"),
    ("ru", "preferences", "report_format", "wants short bullet points", "Как мне лучше оформлять отчёты?", "reports"),
    ("ru", "projects", "bot_project", "Telegram bot for a bakery's orders", "Что я делаю для пекарни?", "bakery"),
    ("ru", "projects", "thesis", "master's thesis on battery recycling", "Какая тема моей диссертации?", "thesis"),
    ("ru", "projects", "renovation", "repainting the home office in June", "Когда я собираюсь делать ремонт?", "renovation"),
    ("ru", "relationships", "partner", "Madina, works as a nurse", "Кем работает моя жена?", "wife"),
    ("ru", "relationships", "mother", "Gulnara lives in Almaty", "Где живёт моя мама?", "mom"),
    ("ru", "relationships", "boss", "Viktor approves the budgets", "Кто утверждает бюджет?", "budget"),
    ("ru", "relationships", "friend", "Timur, plays chess on Sundays", "С кем я играю в шахматы?", "chess"),
    ("ru", "wishes", "learn", "wants to learn the piano", "На чём я хочу научиться играть?", "instrument"),
    ("ru", "wishes", "house", "saving for a flat with a balcony", "На что я коплю деньги?", "savings"),
    ("ru", "notes", "medicine", "takes vitamin D each morning", "Какие таблетки я принимаю?", "medicine"),
    ("ru", "notes", "backup", "external disk in the desk drawer", "Где лежит мой резервный диск?", "backup disk"),
    ("ru", "notes", "parking", "space number 42 in the basement", "Где моё место на стоянке?", "parking"),
    ("ru", "notes", "wifi_guest", "guest network is named Oak", "Как называется сеть для гостей?", "guest network"),
    ("uz", "identity", "name", "Jasur", "Mening ismim nima?", "name"),
    ("uz", "identity", "age", "31", "Yoshim nechada?", "age"),
    ("uz", "identity", "school", "studied at Tashkent IT University", "Qayerda o'qiganman?", "university"),
    ("uz", "preferences", "favorite_sport", "football, supports Pakhtakor", "Qaysi jamoaga muxlislik qilaman?", "team"),
    ("uz", "preferences", "favorite_film", "Interstellar", "Eng yoqtirgan kinoim qaysi?", "movie"),
    ("uz", "preferences", "tea", "green tea after lunch", "Tushlikdan keyin nima ichaman?", "drink"),
    ("uz", "preferences", "browser", "uses Firefox for client work", "Mijoz ishlari uchun qaysi brauzerni ishlataman?", "browser"),
    ("uz", "projects", "shop_site", "online shop for hand-made carpets", "Gilamlar bo'yicha qanday loyiham bor?", "carpet"),
    ("uz", "projects", "exam", "preparing for the IELTS in September", "Qaysi imtihonga tayyorlanyapman?", "exam"),
    ("uz", "projects", "podcast", "starting a podcast about freelancing", "Nima haqida podkast qilmoqchiman?", "podcast"),
    ("uz", "relationships", "brother", "Bekzod is a dentist", "Akam kim bo'lib ishlaydi?", "brother"),
    ("uz", "relationships", "daughter", "Laylo started first grade", "Qizimning ismi nima?", "daughter"),
    ("uz", "relationships", "landlord", "Rustam collects rent on the 5th", "Ijara haqini qachon to'layman?", "rent"),
    ("uz", "relationships", "designer", "Nilufar draws the logos", "Logotiplarni kim chizadi?", "logo"),
    ("uz", "wishes", "car", "hopes to buy an electric car", "Qanday mashina olmoqchiman?", "car"),
    ("uz", "wishes", "trip", "wants to visit Samarkand with parents", "Ota-onam bilan qayerga bormoqchiman?", "trip"),
    ("uz", "notes", "deadline_habit", "finishes invoices on Friday afternoons", "Hisob-fakturalarni qachon tayyorlayman?", "invoice"),
    ("uz", "notes", "glasses", "needs reading glasses at night", "Kechqurun o'qishga nima kerak?", "reading"),
    ("uz", "notes", "server", "home server is in the hallway cupboard", "Uy serverim qayerda turadi?", "server"),
    ("uz", "notes", "blood_type", "O positive", "Qon guruhim qanday?", "blood group"),
]

# Hits of the first measurement. The test fails only when the search gets worse.
MEASURED = {"question": 12, "keyword": 42}


def _measure(monkeypatch, tmp_path) -> dict:
    path = tmp_path / "long_term.json"
    memory: dict = {}
    for _lang, category, key, value, _question, _keyword in CASES:
        # One old date for all, so recency decides nothing and nothing ages.
        memory.setdefault(category, {})[key] = {"value": value, "updated": "2020-01-01"}
    path.write_text(json.dumps(memory), encoding="utf-8")
    monkeypatch.setattr(memory_manager, "MEMORY_PATH", path)

    hits: dict = {"question": {}, "keyword": {}}
    for lang, category, key, value, question, keyword in CASES:
        wanted = f"{category}/{key.replace('_', ' ')}: {value}"
        for way, query in (("question", question), ("keyword", keyword)):
            found = wanted in memory_manager.search_memory(query, limit=8).splitlines()
            hits[way][lang] = hits[way].get(lang, 0) + found
    return hits


def test_recall_has_not_got_worse(monkeypatch, tmp_path):
    assert len(CASES) == 60 == len({(c[1], c[2]) for c in CASES})
    assert [sum(c[0] == lang for c in CASES) for lang in ("en", "ru", "uz")] == [20] * 3

    hits = _measure(monkeypatch, tmp_path)
    print(hits)
    for way, floor in MEASURED.items():
        assert sum(hits[way].values()) >= floor, hits
