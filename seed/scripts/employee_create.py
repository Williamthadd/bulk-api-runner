ROLE_NAME = "Employee"   # always "Employee" for both the primary role and the warehouse role
MAX_NAME = 100    # employee.employee_name varchar(100)
MAX_EMAIL = 100   # employee.employee_email varchar(100)


def text(v):
    if v is None: return ""
    if isinstance(v, float) and v.is_integer(): v = int(v)
    return str(v).strip()


def pick(r, *keys):
    """First non-empty value among the given column names (supports old and new headers)."""
    for k in keys:
        if r.get(k) is not None and text(r.get(k)) != "":
            return r.get(k)
    return None


def phone(v):
    s = text(v).replace(" ", "").replace("-", "")
    if s.startswith("+62"): s = "0" + s[3:]
    elif s.startswith("62"): s = "0" + s[2:]
    elif s and not s.startswith("0"): s = "0" + s   # Excel drops the leading zero of numeric cells
    return s


def transform(rows, ctx):
    items, seen = [], set()
    for r in rows:
        n = r["_row"]
        try:
            name = text(pick(r, "employee_name", "employee name"))
            email = text(r.get("email"))
            ph = phone(pick(r, "phone_number", "phone number"))
            nik = text(r.get("nik"))
            mdi = text(pick(r, "moladin_employee_number", "moladin employee number"))
            warehouse = " ".join(text(pick(r, "warehouse", "warehouse_name", "warehouse name")).split())
            if not name or len(name) > MAX_NAME: raise ValueError(f"employee_name is required (max {MAX_NAME})")
            if "@" not in email or len(email) > MAX_EMAIL: raise ValueError(f"valid email is required (max {MAX_EMAIL})")
            if not ph or len(ph) > 14: raise ValueError("phone_number is required (max 14 chars)")
            if not warehouse: raise ValueError("warehouse (name) is required")
            if not mdi or len(mdi) > 50: raise ValueError("moladin_employee_number is required (max 50)")
            if email.lower() in seen: raise ValueError(f"duplicate email {email} in file")
            seen.add(email.lower())
        except ValueError as e:
            ctx.skip(f"row {n}", str(e)); continue
        if nik and len(nik) != 16:
            ctx.warn(email, f"nik has {len(nik)} digits (expected 16); check that the cell is formatted as Text")
        items.append({"label": email, "body": {
            "employee_email": email,
            "employee_name": name,
            "employee_primary_role": ROLE_NAME,
            "employee_warehouse_role_id": [{"role": ROLE_NAME, "warehouse": warehouse}],
            "moladin_employee_number": mdi,
            "nik": nik,
            "phone_number": ph,
            "status": "active",
        }})
    return items
