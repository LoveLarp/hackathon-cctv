import datetime as dt
import io
import json

import openpyxl

from engine import platedb


def test_normalize():
    assert platedb.normalize("123 abc 02") == "123ABC02"
    assert platedb.normalize("123-АВС-02") == "123ABC02"           # Cyrillic look-alikes
    assert platedb.normalize("1Z3ABC0Z") == "123ABC02"             # OCR digit/letter repair by position
    assert platedb.normalize("777KZ15") == "777KZ15"               # legal-entity 2-letter series
    assert platedb.normalize("A123BCD") == "A123BCD"               # 1993 format
    assert platedb.normalize("") == "NA" and platedb.normalize(None) == "NA" and platedb.normalize("na") == "NA"
    assert platedb.is_valid("123ABC02") and platedb.is_valid("A123BC")
    assert not platedb.is_valid("123ABC21")                        # region out of 01-20
    assert not platedb.is_valid("123ABC00")
    assert platedb.region("123ABC17") == "17"


def test_category_lookup_respects_dates():
    today = dt.date(2026, 11, 26)
    idx = platedb.PlateIndex([
        platedb.PlateRecord("123ABC02", "taxi", valid_to="2026-01-01"),
        platedb.PlateRecord("123ABC02", "resident", valid_from="2026-06-01"),
        platedb.PlateRecord("777KZ15", "subscriber", valid_from="2027-01-01"),
    ])
    assert idx.category("123 АВС 02", today) == "resident"
    assert idx.category("777KZ15", today) is None
    assert idx.category("NA", today) is None


def test_suggest_mapping_multilingual():
    ru = platedb.suggest_mapping(["Госномер", "ФИО владельца", "Категория", "Действует с", "Действует до", "Примечание"])
    assert ru == {"plate": "Госномер", "owner": "ФИО владельца", "category": "Категория", "valid_from": "Действует с",
                  "valid_to": "Действует до", "note": "Примечание"}
    kk = platedb.suggest_mapping(["Нөмір", "Иесі", "Санаты", "Басталу күні", "Аяқталу күні", "Ескертпе"])
    assert kk == {"plate": "Нөмір", "owner": "Иесі", "category": "Санаты", "valid_from": "Басталу күні",
                  "valid_to": "Аяқталу күні", "note": "Ескертпе"}
    en = platedb.suggest_mapping(["Plate number", "Owner", "Category", "Valid from", "Valid to", "Comment"])
    assert en["plate"] == "Plate number" and en["valid_to"] == "Valid to" and en["note"] == "Comment"


def test_plate_crud(api):
    r = api.post("/api/plates", json={"plate": "123 авс 02", "owner": "Ерлан", "category": "taxi"})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["plate"] == "123ABC02"
    assert api.post("/api/plates", json={"plate": "123ABC02", "category": "taxi"}).status_code == 409
    assert api.post("/api/plates", json={"plate": "hello", "category": "taxi"}).status_code == 422
    assert api.post("/api/plates", json={"plate": "555XYZ01", "category": "vip"}).status_code == 422
    r = api.put(f"/api/plates/{p['id']}", json={"plate": "123ABC02", "category": "blacklist",
                                                "valid_from": "01.01.2026", "valid_to": None, "note": "stolen"})
    assert r.json()["valid_from"] == "2026-01-01" and r.json()["category"] == "blacklist"
    assert api.ctx.plate_index.category("123ABC02") == "blacklist"
    assert [x["plate"] for x in api.get("/api/plates", params={"q": "123 abc"}).json()] == ["123ABC02"]
    assert api.get("/api/plates", params={"q": "stolen"}).json()[0]["id"] == p["id"]
    assert api.get("/api/plates", params={"category": "taxi"}).json() == []
    # the module sees the category through Services
    assert api.get("/api/yellow_line/ping").json()["category"] == "blacklist"
    assert api.delete(f"/api/plates/{p['id']}").status_code == 204
    assert api.ctx.plate_index.category("123ABC02") is None


CSV_RU = (
    "Госномер;ФИО;Категория;Действует с;Действует до;Примечание\n"
    "123 АВС 02;Иванов;такси;01.01.2026;31.12.2026;первый\n"
    "garbage;Петров;такси;;;\n"
    ";Пусто;такси;;;\n"
    "777KZ15;ТОО Ромашка;VIP;;;\n"
    "555XYZ01;Сидоров;житель;99.99.2026;;\n"
    "123ABC02;;;;;дубль\n"
    "999OOO05;Ахметов;абонент;2026-02-01;;\n"
)


def test_import_cp1251_with_bad_rows_and_duplicates(api):
    data = CSV_RU.encode("cp1251")
    files = {"file": ("plates.csv", data, "text/csv")}
    pre = api.post("/api/plates/import/preview", files=files)
    assert pre.status_code == 200, pre.text
    pv = pre.json()
    assert pv["columns"][0] == "Госномер" and pv["sample_rows"][0][1] == "Иванов"
    assert pv["suggested_mapping"]["plate"] == "Госномер" and pv["suggested_mapping"]["category"] == "Категория"

    r = api.post("/api/plates/import", files={"file": ("plates.csv", data, "text/csv")},
                 data={"mapping": json.dumps(pv["suggested_mapping"])})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["inserted"] == 2 and res["updated"] == 0 and res["merged"] == 1
    rows = {e["row"]: e["message"] for e in res["errors"]}
    assert set(rows) == {3, 4, 5, 6}
    assert "not a Kazakhstan plate" in rows[3] and "empty" in rows[4] and "category" in rows[5] and "date" in rows[6]
    plates = {p["plate"]: p for p in api.get("/api/plates").json()}
    assert set(plates) == {"123ABC02", "999OOO05"}
    merged = plates["123ABC02"]
    assert merged["owner"] == "Иванов" and merged["note"] == "дубль" and merged["category"] == "taxi"
    assert merged["valid_to"] == "2026-12-31"
    assert plates["999OOO05"]["category"] == "subscriber"

    # re-import updates instead of duplicating
    r = api.post("/api/plates/import", files={"file": ("plates.csv", data, "text/csv")},
                 data={"mapping": json.dumps(pv["suggested_mapping"])})
    assert r.json()["inserted"] == 0 and r.json()["updated"] == 2


def test_import_utf8_sig_and_xlsx(api):
    csv_bom = "﻿plate,owner,category\n001AAA01,A,staff\n".encode("utf-8")
    r = api.post("/api/plates/import", files={"file": ("p.csv", csv_bom, "text/csv")},
                 data={"mapping": json.dumps({"plate": "plate", "owner": "owner", "category": "category"})})
    assert r.json()["inserted"] == 1, r.text

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Нөмір", "Иесі", "Санаты", "Аяқталу күні"])
    ws.append(["002 ВВВ 02", "Б", "мүгедек", dt.datetime(2027, 3, 1)])
    ws.append([12345, "bad", "taxi", None])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx = buf.getvalue()
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    pv = api.post("/api/plates/import/preview", files={"file": ("p.xlsx", xlsx, mime)}).json()
    assert pv["suggested_mapping"]["plate"] == "Нөмір" and pv["suggested_mapping"]["valid_to"] == "Аяқталу күні"
    r = api.post("/api/plates/import", files={"file": ("p.xlsx", xlsx, mime)},
                 data={"mapping": json.dumps(pv["suggested_mapping"])}).json()
    assert r["inserted"] == 1 and [e["row"] for e in r["errors"]] == [3]
    p = [x for x in api.get("/api/plates").json() if x["plate"] == "002BBB02"][0]
    assert p["category"] == "disabled" and p["valid_to"] == "2027-03-01"


def test_import_rejects_junk(api):
    r = api.post("/api/plates/import/preview", files={"file": ("p.xlsx", b"PK\x03\x04garbage", "application/zip")})
    assert r.status_code == 422
    r = api.post("/api/plates/import", files={"file": ("p.csv", b"a,b\n1,2\n", "text/csv")}, data={"mapping": "{}"})
    assert r.json()["errors"][0]["message"].startswith("no column")


def test_export_csv_with_token(api):
    api.post("/api/plates", json={"plate": "123ABC02", "owner": "Ерлан", "category": "taxi", "valid_to": "2026-12-31"})
    anon = api.as_(None)
    assert anon.get("/api/plates/export.csv").status_code == 401
    r = anon.get(f"/api/plates/export.csv?token={api.token}&lang=ru")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    text = r.content.decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0].startswith("Номер,Владелец")
    assert lines[1] == "123ABC02,Ерлан,taxi,,31.12.2026,"
