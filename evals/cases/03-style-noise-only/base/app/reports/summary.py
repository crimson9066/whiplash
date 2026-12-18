def build_summary(rows):
    out = []
    for r in rows:
        out.append({"name": r["name"], "total": r["total"]})
    return out
