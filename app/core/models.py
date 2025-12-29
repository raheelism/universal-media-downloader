from sqlalchemy import Column, Integer, String, DateTime
from app.core.database import Base
from datetime import datetime

class DownloadHistory(Base):
    __tablename__ = "download_history"

    id = Column(Integer, primary_key=True, index=True)
    url = Column(String, index=True)
    title = Column(String)
    format_id = Column(String)
    resolution = Column(String)
    file_path = Column(String)
    status = Column(String) # 'completed', 'failed', 'cancelled'
    timestamp = Column(DateTime, default=datetime.utcnow)
