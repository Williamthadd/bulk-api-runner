def transform(rows, ctx):
    """Auth check: ONE GET request, no file needed.

    GET /api/v1/employee/detail returns the profile of whoever owns the Bearer token, so a
    success here means the token (or auth profile) works. Run (dry run), then Send, and open
    the item in the monitor to see the response.
    """
    return [{"label": "employee detail of the current token"}]
