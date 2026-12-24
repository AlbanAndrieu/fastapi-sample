import os
import random
import secrets
from datetime import datetime
from typing import Optional
from uuid import uuid4

import requests
from fastapi import APIRouter, HTTPException, status
from fastapi_cache.decorator import cache
from fastapi_featureflags import FeatureFlags, feature_enabled, feature_flag

# from fastapi_mail import FastMail, MessageSchema, MessageType
from opentelemetry import trace
from opentelemetry.trace.status import Status, StatusCode
from redis.exceptions import RedisError

from nabla.api.demo.socket.redis import REDIS_CHANNEL, redis
from nabla.auth.controller import AuthController
from nabla.utils.logger import logger
from nabla.utils.misc import timed_operation
from nabla.utils.prometheus import API_REQUEST_COUNTER, API_REQUEST_SUMMARY

router = APIRouter(prefix="/demo")

_DEMO_FEATURE_FLAGS = {
    "web_only": False,
    "web_1": True,
    "web_2": False,
    "web_3": True,
    "web_4": False,
}


def initialize_demo_feature_flags() -> None:
    """Load demo-only feature flags during application startup."""
    FeatureFlags()
    FeatureFlags.load_conf_from_dict(_DEMO_FEATURE_FLAGS)
    FeatureFlags.reload_feature_flags()
    logger.debug(
        "demo_feature_flags_initialized",
        enabled_features=FeatureFlags.get_features(),
    )


# The demo sample project to test the tracing
DEMO_SAMPLE_URL = os.environ.get(
    "DEMO_SAMPLE_URL",
    "http://test-haproxy-demo-ateam.service.gra.dev.consul",
)

POOL = list(range(1, 7))
SIZE = 4


def string_secret():
    return random.sample(POOL, SIZE)  # nosec


def uniform_secret():
    return secrets.randbelow(30)
    # return random.uniform(0, 3)  # nosec


@feature_flag("web_1")
@cache()
@router.get("/random")
async def demo_random():
    try:
        # global redis
        # Redis client: nabla.api.demo.socket.redis (REDIS_URL from settings)
        secret = uniform_secret()
        # Validate interval (don't let users sleep for too long)
        secret = max(1, min(secret, 10))  # Between 1-10 seconds
        logger.info(f"set random number {secret} to redis")
        await redis.set(REDIS_CHANNEL + ".randomnumber", secret)
        logger.info(f"get random number {secret} from redis")
        result = await redis.get(REDIS_CHANNEL + ".randomnumber")
        if result is None:
            return str(uuid4())  # Fallback to uuid if key doesn't exist
        return str(result)
    except RedisError:
        return str(uuid4())  # Fallback to uuid on connection error


@feature_flag("web_1")
@router.get("/items/{item_id}")
async def read_item(item_id: int, q: Optional[str] = None):
    logger.info(f"Get items : {item_id}")  # [logging-fstring-interpolation]
    # Validate interval (don't let users sleep for too long)
    item_id = max(1, min(item_id, 10))  # Between 1-10 seconds
    API_REQUEST_COUNTER.labels(
        method="GET",
        endpoint="/items/{item_id}",
        http_status=200,
    ).inc()
    API_REQUEST_SUMMARY.labels(method="GET", endpoint="/items/{item_id}").observe(0.1)
    # Example of storing data in Redis
    await redis.set(f"{REDIS_CHANNEL}.item_{item_id}", q or "No Query")
    # yield cached_value
    if item_id % 5 == 0:
        # mock io - wait for x seconds
        # seconds = uniform_secret()
        seconds = item_id
        logger.info(f"Sleeping for {seconds} seconds")
        # asyncio.sleep(seconds)
        # await asyncio.sleep(seconds)
        # await run_in_threadpool(time.sleep, seconds)
    cached_value = await redis.get(f"{REDIS_CHANNEL}.item_{item_id}")
    if cached_value is None:
        logger.info(f"Cached value is None for item_id: {item_id}")
        cached_value = "None"
    return {"item_id": item_id, "q": cached_value}


# We are targetting direct demo hotrod service to test tracing
@feature_flag("web_2")
@router.get("/dispatch/customer/{customer_id}")
# def (pas async) : requests est bloquant, FastAPI l'exécute donc dans le pool
# de threads, et demo_internal_api peut l'appeler sans obtenir une coroutine.
def dispatch_customer(customer_id: int, q: Optional[str] = None):
    with timed_operation("demo_dispatch_customer"):
        try:
            logger.info(
                f"Dispatch customer : {customer_id}",
            )  # [logging-fstring-interpolation]
            # API_REQUEST_COUNTER.labels(
            #     method="GET",
            #     endpoint="/dispatch/customer/{customer_id}",
            #     http_status=200,
            # ).inc()
            # API_REQUEST_SUMMARY.labels(
            #     method="GET", endpoint="/dispatch/customer/{customer_id}"
            # ).observe(0.1)
            # Paramètre encodé par requests (pas d'interpolation dans l'URL) et
            # vérification TLS conservée : CodeQL py/partial-ssrf et
            # py/request-without-cert-validation (alertes 216 et 220).
            response = requests.get(
                f"{DEMO_SAMPLE_URL}/dispatch",
                params={"customer": customer_id},
                timeout=1,
            )
            response.raise_for_status()
            logger.info(f"Dispatch customer response is : {response.json()}")
            return {response.json()["ETA"]}
        except Exception as ex:
            logger.error(f"Error while dispatching customer due to: {ex}")
            span = trace.get_current_span()
            # generate random number
            seconds = uniform_secret()
            # record_exception converts the exception into a span event.
            exception = IOError("Failed at " + str(seconds))
            span.record_exception(exception)
            span.set_attributes({"est": True})
            # Update the span status to failed.
            span.set_status(Status(StatusCode.ERROR, "internal error"))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Got sadness",
            ) from ex
        finally:
            logger.info("Dispatch customer done")


@router.get("/auth")
def root():
    logger.info("Hello")
    """
    Root endpoint that provides a welcome message and documentation link.
    """
    return AuthController.read_root()


# We are targetting dev service
@feature_flag("web_4")
@router.get("/dev/heatlh")
async def demo_dev_health():
    if feature_enabled("web_3"):
        with timed_operation("demo_dev_health"):
            try:
                logger.info("Test demo service health")  # [logging-fstring-interpolation]
                response = requests.request(
                    "GET",
                    "http://frontnuxt-stats.service.gra.dev.consul/health",
                    timeout=1,
                )
                response.raise_for_status()
                logger.info("Demo response is : %s", response.json())
                return {response.json()}
            except Exception as ex:
                logger.error(f"Error while dispatching customer due to: {ex}")
                span = trace.get_current_span()
                # generate random number
                seconds = uniform_secret()
                # record_exception converts the exception into a span event.
                exception = IOError("Failed at " + str(seconds))
                span.record_exception(exception)
                span.set_attributes({"est": True})
                # Update the span status to failed.
                span.set_status(Status(StatusCode.ERROR, "internal error"))
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Got sadness",
                ) from ex
            finally:
                logger.info("Test demo service health done")


@feature_flag("web_4")
@router.get("/internal-api/")
def demo_internal_api():
    logger.info("Dispatch customer (for tracing)")
    customer_ids = [123, 392, 731, 567]
    for customer_id in customer_ids:
        dp_customer_id = dispatch_customer(customer_id)
        logger.info(f"Dispatched customer : {dp_customer_id}")
    return status.HTTP_200_OK


# Define Tool 1: Add two numbers
@router.get("/add", operation_id="add")
def add(a: int, b: int) -> int:
    """Add two numbers. Use this for any arithmetic addition."""
    return a + b


# Define Tool 2: Greet someone
# @mcp.tool
@router.get("/greet_user/{name}", operation_id="greet")
def greet_user(name: str) -> str:
    """Greet someone by name"""
    return f"Hello, {name}! Welcome to the MCP server."


# Define Tool 3: Multiply numbers
@router.get("/multiply")
def multiply(a: float, b: float) -> float:
    """Multiply two numbers"""
    return a * b


# Define Tool 4: Get current time
@router.get("/get_time", operation_id="get_time")
def get_time() -> str:
    """Get the current time"""
    return datetime.now().strftime("%I:%M %p")


@cache(expire=60)
@router.get("/message")
def demo_message():
    logger.info("demo_message")
    return {"Hello": "World"}


# @router.post("/email")
# async def simple_send(email: EmailSchema) -> JSONResponse:
#     html = """<p>Hi this test mail, thanks for using Fastapi-mail</p> """
#     message = MessageSchema(
#         subject="Fastapi-Mail module",
#         recipients=email.dict().get("email"),
#         body=html,
#         subtype=MessageType.html,
#     )
#     fm = FastMail(conf)
#     await fm.send_message(message)
#     return JSONResponse(status_code=200, content={"message": "email has been sent"})
