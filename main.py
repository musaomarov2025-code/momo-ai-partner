
from fastapi import FastAPI
import uvicorn
import os

app = FastAPI(title="Momo AI Partner")

@app.get("/")
def home():
    return {
        "status": "online",
        "name": "Momo AI Partner",
        "message": "Server is running!"
    }

@app.get("/health")
def health():
    return {"status": "ok"}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    uvicorn.run(app, host="0.0.0.0", port=port)
