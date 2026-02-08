from fastapi import FastAPI

app = FastAPI(title="Discord Bot Admin Panel")


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/")
async def index():
    return {"message": "Web panel skeleton. Discord OAuth2 and UI will be added here."}

