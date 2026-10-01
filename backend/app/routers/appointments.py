"""Appointments: CRUD + booking with Google Calendar sync."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Appointment
from ..services.calendar_sync import CalendarSync

router = APIRouter()
calendar = CalendarSync()


class AppointmentIn(BaseModel):
    customer_name: str
    customer_phone: str = ""
    starts_at: datetime
    ends_at: datetime
    service: str = ""


class RescheduleIn(BaseModel):
    starts_at: datetime
    ends_at: datetime


class AppointmentOut(AppointmentIn):
    id: int
    status: str

    class Config:
        from_attributes = True


@router.get("/appointments", response_model=list[AppointmentOut])
def list_appointments(db: Session = Depends(get_db), upcoming_only: bool = True):
    q = db.query(Appointment).filter(Appointment.status == "booked")
    if upcoming_only:
        q = q.filter(Appointment.starts_at >= datetime.utcnow())
    return q.order_by(Appointment.starts_at).all()


@router.post("/appointments/book", response_model=AppointmentOut)
def book_appointment(data: AppointmentIn, db: Session = Depends(get_db)):
    """Book + push to Google Calendar. Used by dashboard and the voice brain's tool path."""
    if data.ends_at <= data.starts_at:
        raise HTTPException(400, "ends_at must be after starts_at")
    clash = (db.query(Appointment)
             .filter(Appointment.status == "booked",
                     Appointment.starts_at < data.ends_at,
                     Appointment.ends_at > data.starts_at)
             .first())
    if clash:
        raise HTTPException(409, "That slot is already booked")
    appt = Appointment(**data.model_dump())
    appt.google_event_id = calendar.create_event(
        summary=f"{data.service or 'Appointment'} — {data.customer_name}",
        starts_at=data.starts_at, ends_at=data.ends_at,
        description=f"Booked via AI assistant", attendee_phone=data.customer_phone)
    db.add(appt)
    db.commit()
    db.refresh(appt)
    return appt


@router.post("/appointments/{appt_id}/reschedule", response_model=AppointmentOut)
def reschedule_appointment(appt_id: int, data: RescheduleIn,
                           db: Session = Depends(get_db)):
    """Move a booking + move its calendar event. Used by the brain's tool path."""
    appt = db.query(Appointment).get(appt_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    if appt.status != "booked":
        raise HTTPException(409, "That appointment is not active")
    if data.ends_at <= data.starts_at:
        raise HTTPException(400, "ends_at must be after starts_at")
    clash = (db.query(Appointment)
             .filter(Appointment.id != appt_id,
                     Appointment.status == "booked",
                     Appointment.starts_at < data.ends_at,
                     Appointment.ends_at > data.starts_at)
             .first())
    if clash:
        raise HTTPException(409, "That slot is already booked")
    appt.starts_at = data.starts_at
    appt.ends_at = data.ends_at
    calendar.update_event(
        appt.google_event_id, starts_at=data.starts_at, ends_at=data.ends_at,
        summary=f"{appt.service or 'Appointment'} — {appt.customer_name}")
    db.commit()
    db.refresh(appt)
    return appt


@router.post("/appointments/{appt_id}/cancel")
def cancel_appointment(appt_id: int, db: Session = Depends(get_db)):
    appt = db.query(Appointment).get(appt_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    appt.status = "cancelled"
    calendar.delete_event(appt.google_event_id)
    db.commit()
    return {"ok": True}
