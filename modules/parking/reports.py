"""Receipt PDF for one parking session."""
from __future__ import annotations

from modules.common.i18n import describe_vehicle, tr
from modules.common.pdf import build_pdf
from modules.common.runtime import fmt_dt, fmt_duration, fmt_kzt, snapshot_bytes

from . import tariff as tariff_engine
from .models import PKSession


def receipt_pdf(mod, r: PKSession, lang: str) -> bytes:
    svc = mod.services
    now = svc.now()
    d = mod.dto(r, now)
    t = mod.tariff
    mult = tariff_engine.multiplier(t, r.category)
    cap = f" · {tr(lang, 'pk.cap')} {fmt_kzt(t['daily_cap'])}" if t.get("daily_cap") else ""
    tariff_line = (f"{tr(lang, 'pk.day_rate')} {t['day_rate']:g} {tr(lang, 'pk.per_hour')}, "
                   f"{tr(lang, 'pk.night_rate')} {t['night_rate']:g} {tr(lang, 'pk.per_hour')} "
                   f"({t['night_from']}–{t['night_to']}) · {tr(lang, 'pk.unit.' + t['unit'])} · "
                   f"{tr(lang, 'pk.grace')} {t['grace_min']:g} {'min' if lang == 'en' else 'мин'}{cap}")
    rows = [
        (tr(lang, "plate"), r.plate),
        (tr(lang, "vehicle"), describe_vehicle(lang, r.vehicle_cls, r.body, r.colour)),
        (tr(lang, "pk.space"), f"{r.space_label} · {tr(lang, 'camera')} #{r.camera_id}"),
        (tr(lang, "pk.entry"), fmt_dt(r.entry_ts)),
        (tr(lang, "pk.exit"), fmt_dt(r.exit_ts)),
        (tr(lang, "duration"), fmt_duration(d["duration_s"])),
        (tr(lang, "pk.tariff"), tariff_line),
    ]
    if r.category:
        rows.append((tr(lang, "category"), f"{tr(lang, 'enum.category.' + r.category)} · "
                                           f"{tr(lang, 'pk.multiplier')} {float(mult):g}"))
    rows += [
        (tr(lang, "status"), tr(lang, f"enum.sstate.{d['state']}")),
        (tr(lang, "pk.amount"), fmt_kzt(d["amount_kzt"])),
    ]
    mrp = int(mod.setting("mrp_kzt", 4325))
    footer = [tr(lang, "tz_note"), tr(lang, "pk.fine_info", fine=fmt_kzt(mrp))]
    note = tr(lang, "pk.open_note") if r.exit_ts is None else None
    return build_pdf(
        title=f"{tr(lang, 'pk.title')} #{r.id}",
        note=note,
        rows=rows,
        photos=[(f"{tr(lang, 'pk.photo_entry')} · {fmt_dt(r.entry_ts)}", snapshot_bytes(svc, r.entry_snapshot_id, "frame")),
                (f"{tr(lang, 'pk.photo_exit')} · {fmt_dt(r.exit_ts)}", snapshot_bytes(svc, r.exit_snapshot_id, "frame"))],
        small_photo=(tr(lang, "plate"), snapshot_bytes(svc, r.entry_snapshot_id, "plate")),
        footer=footer,
        missing_photo=tr(lang, "no_photo"),
    )
