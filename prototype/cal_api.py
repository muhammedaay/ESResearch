"""All requests traverse the launcher's same-origin JSON boundary."""

import json
from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from cal_routes import Refusal, check
from cal_session import Session


def register(app):
    session = Session()

    @app.post("/api/calibration")
    async def operation(request: Request):
        try:
            check(not request.url.query)
            q = json.loads((await request.body()).decode())
            result = await run_in_threadpool(session.run, q)
            return result if isinstance(result, Response) else JSONResponse(result)
        except Refusal as e:
            return JSONResponse({"error": str(e)}, 422)
        except Exception:
            return JSONResponse(
                {
                    "error": "Invalid format or numerical range. Check the template, units and physical domain."
                },
                422,
            )

    return session
