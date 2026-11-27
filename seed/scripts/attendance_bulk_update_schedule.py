from collections import OrderedDict
from datetime import datetime, date, time


def to_date(v):
    if isinstance(v, datetime): return v.date()
    if isinstance(v, date): return v
    return datetime.strptime(str(v).strip(), "%Y-%m-%d").date()


def to_time(v, name):
    if v is None or str(v).strip() == "": raise ValueError(f"{name} is required")
    if isinstance(v, datetime): v = v.time()
    if not isinstance(v, time):
        try:
            h, m = str(v).strip().split(":")[:2]
            v = time(int(h), int(m))
        except ValueError:
            raise ValueError(f"{name} must be hh:mm, got {v!r}")
    secs = round((v.hour*3600 + v.minute*60 + v.second + v.microsecond/1e6) / 60) * 60
    if secs >= 86400: raise ValueError(f"{name} out of range")
    return time(secs // 3600, secs % 3600 // 60)


def pick(r, *keys):
    """First non-empty value among the given column names (supports old and new headers)."""
    for k in keys:
        if r.get(k) is not None and str(r.get(k)).strip() != "":
            return r.get(k)
    return None


def transform(rows, ctx):
    """Excel rows -> ONE request body: an array with one element per (email, warehouse_name).

    Columns: email, warehouse_name, date, current_start_time, current_end_time,
             updated_date, updated_start_time, updated_end_time.
    Times are sent as "HH:MM". updated_date is optional: when blank it defaults to `date`
    (the shift stays on the same day).
    """
    groups = OrderedDict()  # (email, warehouse) lower-cased -> group
    for r in rows:
        n = r["_row"]
        email = str(r.get("email") or "").strip().lower()
        wh = " ".join(str(pick(r, "warehouse_name", "updated_warehouse", "warehouse") or "").split())
        if not email or not wh:
            ctx.skip(f"row {n}", "email and warehouse_name are required"); continue
        g = groups.setdefault((email, wh.lower()),
                              {"email": email, "warehouse_name": wh, "errors": [], "shifts": {}})
        try:
            if "@" not in email: raise ValueError(f"email is not valid: {email!r}")
            d = to_date(r.get("date"))
            cs, ce = to_time(r.get("current_start_time"), "current_start_time"), to_time(r.get("current_end_time"), "current_end_time")
            ud = to_date(r.get("updated_date")) if pick(r, "updated_date") is not None else d
            us, ue = to_time(r.get("updated_start_time"), "updated_start_time"), to_time(r.get("updated_end_time"), "updated_end_time")
            if ce <= cs: raise ValueError("current_end_time must be after current_start_time")
            if ue <= us: raise ValueError("updated_end_time must be after updated_start_time")
            key = (d, cs, ce)  # identifies which existing shift is being changed
            if key in g["shifts"]:
                raise ValueError(f"duplicate row for the shift {d} {cs:%H:%M}-{ce:%H:%M}")
            g["shifts"][key] = {
                "current_end_time": f"{ce:%H:%M}",
                "current_start_time": f"{cs:%H:%M}",
                "date": d.isoformat(),
                "updated_date": ud.isoformat(),
                "updated_end_time": f"{ue:%H:%M}",
                "updated_start_time": f"{us:%H:%M}",
            }
        except (ValueError, TypeError) as e:
            g["errors"].append(f"row {n}: {e}")

    body = []
    for g in groups.values():
        if g["errors"]:
            ctx.skip(f"{g['email']} / {g['warehouse_name']}", "; ".join(g["errors"])); continue
        body.append({
            "email": g["email"],
            "schedules": [g["shifts"][k] for k in sorted(g["shifts"])],
            "warehouse_name": g["warehouse_name"],
        })

    if not body:
        return []
    return [{"label": f"{len(body)} employee schedule group(s)", "body": body}]
