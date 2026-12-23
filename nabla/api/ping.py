import cProfile
import os
import time

import httpx
import pyroscope
from fastapi import APIRouter, HTTPException, Response
from fastapi.concurrency import run_in_threadpool
from opentelemetry.propagate import inject

from nabla.config_settings import DD_TRACE_ENABLED
from nabla.utils.datadog_config import datadog_trace
from nabla.utils.logger import logger

EXPOSE_HOST = os.environ.get("EXPOSE_HOST", "localhost")
EXPOSE_PORT = int(os.environ.get("EXPOSE_PORT", "8080"))
EXPOSE_ENV = os.environ.get("EXPOSE_ENV", "DEV")

TARGET_ONE_HOST = os.environ.get(
    "TARGET_ONE_HOST",
    EXPOSE_HOST,
    # "fastapi-sample.service.gra" + EXPOSE_ENV + "consul",
)
TARGET_TWO_HOST = os.environ.get(
    "TARGET_TWO_HOST",
    EXPOSE_HOST,
    # "fastapi-sample.service.gra" + EXPOSE_ENV + "consul",
)

router = APIRouter()


@router.get("/ping")
async def ping():
    # some async operation could happen here
    # example: `notes = await get_all_notes()`
    return {"ping": "pong!"}


@router.get("/io_task")
async def io_task():
    with datadog_trace(
        enabled=DD_TRACE_ENABLED,
        name="io_task",
        service="ping_io_task_helper",
    ):
        time.sleep(1)
        logger.info("io task completed")
        # If you must call sync code:
        return {"IO bound task finish": await run_in_threadpool(time.sleep, 1)}


def work(n):
    for i in range(n):
        i * i * i  # pyright: ignore # [pointless-statement]


@router.get("/cpu_task")
async def cpu_task():
    with pyroscope.tag_wrapper({"function": "fast"}):
        work(1000)
    logger.info("cpu task completed")

    return "CPU bound task finish!"


# Profilage de démo (auto-appels HTTP, stats sur stdout) : réservé à ENV=dev,
# sinon son ReadTimeout en production donne un 500 signalé par ZAP 10023.
@router.get("/profile-me", include_in_schema=os.environ.get("ENV") == "dev")
async def profile_me():
    if os.environ.get("ENV") != "dev":
        raise HTTPException(status_code=404)
    pr = cProfile.Profile()
    pr.enable()
    result = await chain()  # Business logic to be analyzed
    pr.disable()
    pr.print_stats(sort="cumulative")  # Sort by cumulative time to identify bottlenecks
    return result


# Route de démo qui plante volontairement : réservée à ENV=dev, sinon le
# scan DAST de production la signale comme divulgation d'erreur (ZAP 10023).
@router.get("/error_test", include_in_schema=os.environ.get("ENV") == "dev")
async def error_test(response: Response):
    if os.environ.get("ENV") != "dev":
        raise HTTPException(status_code=404)
    logger.error("got error!!!!")
    raise ValueError("value error")


@router.get("/chain")
async def chain():
    headers: dict[str, str] = {}
    inject(headers)  # inject trace info to header
    logger.critical(headers)

    async with httpx.AsyncClient(
        timeout=5.0,
        limits=httpx.Limits(max_connections=100),
    ) as client:
        r = await client.get(
            f"http://localhost:{EXPOSE_PORT}/",
            headers=headers,
        )
        logger.info(r.text)
    async with httpx.AsyncClient(
        timeout=5.0,
        limits=httpx.Limits(max_connections=100),
    ) as client:
        r = await client.get(
            f"http://{TARGET_ONE_HOST}:{EXPOSE_PORT}/io_task",
            headers=headers,
        )
        logger.info(r.text)
    async with httpx.AsyncClient(
        timeout=5.0,
        limits=httpx.Limits(max_connections=100),
    ) as client:
        r = await client.get(
            f"http://{TARGET_TWO_HOST}:{EXPOSE_PORT}/cpu_task",
            headers=headers,
        )
        logger.info(r.text)

    logger.info("Chain Finished")
    return {"path": "/chain"}
