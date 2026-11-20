from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional
from app.db import get_db
from app.models import Alert
from app.schemas import AlertResponse, AlertTypeEnum, SeverityEnum
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/alerts", response_model=list[AlertResponse])
def get_alerts(
    severity: Optional[SeverityEnum] = None,
    type: Optional[AlertTypeEnum] = None,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    acknowledged: Optional[bool] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    """Get alert history with filters."""
    query = db.query(Alert)
    
    if severity:
        query = query.filter(Alert.severity == severity)
    if type:
        query = query.filter(Alert.type == type)
    if from_date:
        query = query.filter(Alert.ts_utc >= from_date)
    if to_date:
        query = query.filter(Alert.ts_utc <= to_date)
    if acknowledged is not None:
        query = query.filter(Alert.acknowledged == acknowledged)
    
    alerts = query.order_by(Alert.ts_utc.desc()).offset(offset).limit(limit).all()
    
    # Return in chronological order
    return list(reversed(alerts))


@router.post("/api/alerts/{alert_id}/ack")
def acknowledge_alert(alert_id: int, db: Session = Depends(get_db)):
    """Acknowledge an alert."""
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    alert.acknowledged = True
    alert.acknowledged_at = datetime.utcnow()
    db.commit()
    
    return {"status": "acknowledged", "alert_id": alert_id}


@router.get("/api/alerts/export.csv")
def export_alerts_csv(
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    db: Session = Depends(get_db)
):
    """Export alerts as CSV."""
    from fastapi.responses import Response
    import csv
    from io import StringIO
    
    query = db.query(Alert)
    if from_date:
        query = query.filter(Alert.ts_utc >= from_date)
    if to_date:
        query = query.filter(Alert.ts_utc <= to_date)
    
    alerts = query.order_by(Alert.ts_utc.desc()).all()
    
    # Create CSV
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "ts_utc", "device_id", "type", "severity", "sensor", "value", "threshold", "message", "acknowledged", "acknowledged_at"])
    
    for alert in reversed(alerts):
        writer.writerow([
            alert.id,
            alert.ts_utc.isoformat(),
            alert.device_id,
            alert.type,
            alert.severity,
            alert.sensor or "",
            alert.value or "",
            alert.threshold or "",
            alert.message,
            alert.acknowledged,
            alert.acknowledged_at.isoformat() if alert.acknowledged_at else ""
        ])
    
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=alerts.csv"}
    )
