import os

import uvicorn

from app.config import HOST, PORT


if __name__ == "__main__":
    os.environ.setdefault("OLLAMA_NO_CLOUD", "1")
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False)
