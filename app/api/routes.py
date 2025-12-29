from fastapi import APIRouter, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from app.core.downloader import downloader
from app.core.websockets import manager
from app.core.database import get_db
from app.core.models import DownloadHistory
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid
import os
import asyncio
import json

router = APIRouter()

class ExtractRequest(BaseModel):
    url: str

class DownloadRequest(BaseModel):
    url: str
    format_id: str
    resolution: str
    client_id: str

@router.post("/extract")
async def extract_metadata(request: ExtractRequest):
    try:
        loop = asyncio.get_event_loop()
        info = await loop.run_in_executor(None, downloader.extract_info, request.url)
        
        formats = []
        seen_res = set()
        for f in info.get('formats', []):
            if f.get('vcodec') != 'none' and f.get('height'):
                res = f"{f.get('height')}p"
                if res not in seen_res:
                    formats.append({
                        'format_id': f['format_id'],
                        'resolution': res,
                        'ext': f['ext'],
                        'filesize': f.get('filesize') or f.get('filesize_approx', 0)
                    })
                    seen_res.add(res)
        
        formats.sort(key=lambda x: int(x['resolution'].replace('p', '')), reverse=True)

        return {
            "title": info.get('title'),
            "thumbnail": info.get('thumbnail'),
            "duration": info.get('duration'),
            "formats": formats
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

def download_task(url: str, format_id: str, client_id: str, db_id: int):
    def progress_hook(d):
        if d['status'] == 'downloading':
            try:
                percent = d.get('_percent_str', '0%').replace('%','')
                speed = d.get('_speed_str', '0')
                eta = d.get('_eta_str', '0')
                msg = json.dumps({
                    "type": "progress",
                    "percent": percent,
                    "speed": speed,
                    "eta": eta
                })
                asyncio.run(manager.send_personal_message(msg, client_id))
            except Exception as e:
                print(f"Websocket error: {e}")
        elif d['status'] == 'finished':
            msg = json.dumps({
                "type": "completed",
                "filename": os.path.basename(d['filename'])
            })
            asyncio.run(manager.send_personal_message(msg, client_id))

    try:
        filename = f"downloads/%(title)s.%(ext)s"
        downloader.download_video(url, format_id, filename, progress_hook)
        
        # Update DB status to completed
        asyncio.run(update_download_status(db_id, "completed"))
        
    except Exception as e:
        msg = json.dumps({"type": "error", "message": str(e)})
        asyncio.run(manager.send_personal_message(msg, client_id))
        asyncio.run(update_download_status(db_id, "failed"))

async def update_download_status(db_id: int, status: str):
    from app.core.database import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(DownloadHistory).where(DownloadHistory.id == db_id))
        entry = result.scalar_one_or_none()
        if entry:
            entry.status = status
            await session.commit()

@router.post("/download")
async def start_download(request: DownloadRequest, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    # Create DB entry
    db_entry = DownloadHistory(
        url=request.url,
        format_id=request.format_id,
        resolution=request.resolution,
        status="pending"
    )
    db.add(db_entry)
    await db.commit()
    await db.refresh(db_entry)

    background_tasks.add_task(download_task, request.url, request.format_id, request.client_id, db_entry.id)
    return {"status": "started", "job_id": db_entry.id}

@router.get("/history")
async def get_history(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(DownloadHistory).order_by(DownloadHistory.timestamp.desc()))
    history = result.scalars().all()
    return history

@router.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    await manager.connect(websocket, client_id)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, client_id)
