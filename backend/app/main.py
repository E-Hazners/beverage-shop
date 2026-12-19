"""AllCash REST API: application setup and error handling. The endpoints are in app/routers."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .database import Base, engine
from .routers import accounts, catalogue, orders
from .services import BusinessError


@asynccontextmanager
async def lifespan(_):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="AllCash: Beverage Sales and Delivery System", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
for module in (accounts, catalogue, orders):
    app.include_router(module.router)

FRIENDLY = {
    "email": "Enter a full email address, for example name@example.com",
    "password": "The password must have at least 8 characters",
    "new_password": "The new password must have at least 8 characters",
    "full_name": "Enter your full name",
    "address": "Enter a delivery address of at least 5 characters",
}


@app.exception_handler(BusinessError)
async def business_error(_, exc: BusinessError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def validation_error(_, exc: RequestValidationError):
    """Turn the list of technical validation errors into one sentence for the user."""
    messages = []
    for error in exc.errors():
        field = str(error["loc"][-1])
        reason = error["msg"].removeprefix("Value error, ")
        if field != "body":
            reason = FRIENDLY.get(field) or f"{field.replace('_', ' ').capitalize()}: {reason}"
        messages.append(reason)
    return JSONResponse(status_code=422, content={"detail": ". ".join(dict.fromkeys(messages))})
