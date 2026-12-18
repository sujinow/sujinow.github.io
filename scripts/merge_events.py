"""Merge collection reports without modifying human review or restaurant data."""
import hashlib
import json
import re
from datetime import datetime, date, timedelta, timezone
from pathlib import Path

OUT = Path("data/event-candidates.json")
NOW = datetime.now(timezone(timedelta(hours=9))).isoformat()
FIELDS = ("title", "location", "startDate", "endDate", "sourceUrl", "sourceStatusRaw",
          "category", "audience", "price", "hours", "scheduleNote", "registrationPeriod",
          "registrationStatus", "registrationState", "capacity", "waiting",
          "posterCandidateUrl", "detailVerified", "collectedAt")

def clean(v):
    if isinstance(v, str):
        v = v.strip()
        if v in ("", ".", "-", "미정", "기타", "미확인", "없음"):
            return None
    return v

def category(x):
    title = x.get("title", "")
    if x.get("source") == "용인시 도서관":
        return "도서관 프로그램"
    if re.search(r"마켓|플리마켓|팝업|pop-up", title, re.I):
        return "팝업·마켓"
    if re.search(r"어린이|키즈|상상의숲|체험|놀이터|가족|요리조리|상상파티시엘", title):
        return "어린이 체험"
    return "공연·전시"

def run():
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"items": []}
    records = {x["id"]: x for x in previous["items"]}
    summary = {}
    failures = []
    configs = [("event-report.json", "현대백화점 판교점", "판교"),
               ("lotte-report.json", "롯데몰 수지점", "수지"),
               ("local-report.json", None, None)]
    for file, source, region in configs:
        try:
            report = json.loads(Path(file).read_text(encoding="utf-8"))
            local = source is None
            incoming = report["candidates"] if local else report["items"]
            if local and report.get("version") != "local-pilot-4":
                raise ValueError("collect_local.py 4차 버전이 필요합니다")
            if not isinstance(incoming, list):
                raise ValueError("Invalid report")
            stamp = report.get("updatedAt") or NOW
            count = 0
            for raw in incoming:
                x = dict(raw)
                if not x.get("title") or x.get("status") == "fetch_error":
                    continue
                src = x.get("source") if local else source
                if local:
                    if src not in ("용인문화재단", "용인시 도서관") or not x.get("id"):
                        continue
                    ident = str(x["id"])
                    key = src + ":" + ident
                    x["category"] = category(x)
                    x["hours"] = x.get("time") or x.get("schedule")
                else:
                    key = src + ":" + str(x.get("eventId") or hashlib.sha256(x["title"].encode()).hexdigest()[:20])
                reg = x.get("region") if local else region
                x["collectedAt"] = stamp
                value = {k: clean(x.get(k)) for k in FIELDS}
                if local and isinstance(value.get("price"), str) and re.fullmatch(r"[0-9,]+", value["price"]):
                    value["price"] = None if value["price"] == "0" else value["price"] + "원"
                # Retain prior basic fields on incomplete fetch, but do not carry forward
                # old registration status or counts as if freshly verified.
                old = records.get(key, {})
                for k in ("title","location","startDate","endDate","audience","price","hours","posterCandidateUrl","sourceUrl"):
                    if not value.get(k) and old.get(k):
                        value[k] = old[k]
                value.update(id=key, source=src, region=reg or ("용인" if local else region))
                records[key] = value
                count += 1
            summary[file] = count
            if report.get("errors") or report.get("detailErrors"):
                failures.append(file + ": 일부 수집 오류")
        except (OSError, ValueError, KeyError, TypeError) as e:
            failures.append(file + ": " + str(e))
    OUT.parent.mkdir(exist_ok=True)
    result = {"items": list(records.values()), "lastMergedAt": NOW}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Merged:", summary, "Total:", len(records))
    for failure in failures:
        print("::warning::" + failure)
    Path("merge-status.json").write_text(json.dumps({"sources": summary, "warnings": failures}, ensure_ascii=False), encoding="utf-8")
    if not summary:
        raise SystemExit("No valid reports; existing records retained")

if __name__ == "__main__":
    run()
