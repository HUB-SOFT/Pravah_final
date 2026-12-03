#!/usr/bin/env python3
"""Convenience launcher: python run.py"""
import uvicorn

from app.config import settings

if __name__ == "__main__":
    print(f"  {settings.APP_NAME} — {settings.APP_TAGLINE}")
    print(f"  API docs : http://{settings.HOST}:{settings.PORT}/api/docs")
    print(f"  App      : http://{settings.HOST}:{settings.PORT}/")
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=False)
