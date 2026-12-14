"""Stable UI hints for rejected requests. Scientific modules decide validity."""

from fastapi.responses import JSONResponse


def rejected(exc, code, category="input", field=None):
    data = dict(error=str(exc), code=code, category=category)
    if field is not None and category == "input":
        data["field"] = field
    return JSONResponse(data, 422)


def tagged(exc, code, category, field=None):
    exc.hint = (code, category, field)
    return exc


def study_error(exc, kind, body):
    return rejected(exc, *getattr(exc, "hint", (kind + ".refused", "operation", None)))
