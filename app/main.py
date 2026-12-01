from fastapi import FastAPI

app = FastAPI(title="blog api")


@app.get("/health")
def health():
    return {"status": "ok"}
