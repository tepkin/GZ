"""Точка входа: python -m app."""
import uvicorn

from app.server import create_app

if __name__ == '__main__':
    uvicorn.run(create_app(), host='0.0.0.0', port=8000)