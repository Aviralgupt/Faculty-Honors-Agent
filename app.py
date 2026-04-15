import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import uvicorn

# Load variables from .env file
load_dotenv()

from agent import MultiAgentOrchestrator

app = FastAPI(title="Faculty Honors Agent API")

# Store active sessions
sessions = {}

# Define request/response models
class ChatRequest(BaseModel):
    message: str
    session_id: str

class ChatResponse(BaseModel):
    reply: str

@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest):
    """API Endpoint to handle AI interactions."""
    # Ensure fresh agent for each unique frontend session
    if req.session_id not in sessions:
        has_gemini = bool(os.environ.get("GEMINI_API_KEY"))
        sessions[req.session_id] = MultiAgentOrchestrator(
            use_llm=has_gemini, 
            llm_provider="gemini" if has_gemini else "openai"
        )
    
    orchestrator = sessions[req.session_id]
    def status_callback(msg: str):
        # We could stream status updates, but for a standard fetch we rely on the final output.
        pass

    # Process the message
    response_text = orchestrator.process_message(req.message, callbacks={"status": status_callback})
    return ChatResponse(reply=response_text)


# Serve Static Assets (Mount frontend directory)
frontend_path = os.path.join(os.path.dirname(__file__), "frontend")
app.mount("/static", StaticFiles(directory=frontend_path), name="static")

@app.get("/")
async def root():
    """Serves the index.html page as the root application."""
    return FileResponse(os.path.join(frontend_path, "index.html"))

if __name__ == "__main__":
    print("Starting Faculty Honors Web Server on http://localhost:8000")
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
