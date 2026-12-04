"""Проверка целостности контента и импортов (smoke test)."""
import os, sys, json, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "libs"))

import config
from content.loader import store
from content import catalog

files = [f for f in glob.glob(os.path.join("content", "**", "*.json"), recursive=True)]
print(f"JSON files: {len(files)}")
bad = []
total_q = total_lessons = 0
for f in files:
    try:
        with open(f, encoding="utf-8") as fh:
            d = json.load(fh)
        topics = d["topics"]
        q = sum(len(t.get("questions", [])) for t in topics)
        l = sum(len(t.get("lessons", [])) for t in topics)
        total_q += q; total_lessons += l
        for t in topics:
            for qq in t.get("questions", []):
                assert len(qq.get("options", [])) == 4, f"{f}: {qq.get('id')} options!=4"
                assert 0 <= qq.get("correct_index", -1) <= 3, f"{f}: {qq.get('id')} bad idx"
                assert 1 <= qq.get("difficulty", 0) <= 5, f"{f}: {qq.get('id')} bad diff"
    except Exception as e:
        bad.append(f"{f}: {e}")

print(f"TOTAL questions={total_q} lessons={total_lessons}")
print(f"BAD files: {len(bad)}")
for b in bad:
    print("  ", b)

print("\n--- catalog coverage ---")
missing = []
for exam, meta in catalog.EXAMS.items():
    for sid in meta["subjects"]:
        has = store.has_subject(exam, sid)
        nq = store.count_questions(exam, sid)
        if not has:
            missing.append(f"{exam}/{sid}")
        print(f"  {exam}/{sid}: loaded={has} q={nq} lessons={store.count_lessons(exam, sid)}")
print("MISSING:", missing)

print("\n--- imports ---")
import handlers.start, handlers.menu, handlers.lessons, handlers.tests
import handlers.subscription, handlers.progress, handlers.ai
import bot
print("All modules import OK")
print("BOT_TOKEN set:", bool(config.BOT_TOKEN))
print("AI key set:", bool(config.AI_API_KEY), "| model:", config.AI_MODEL, "| base:", config.AI_BASE_URL)
print("Plans:", [(p['id'], p['stars']) for p in config.SUBSCRIPTION_PLANS])
