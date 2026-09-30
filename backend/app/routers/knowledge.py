"""Knowledge base CRUD — the facts the assistant answers from."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import KnowledgeItem

router = APIRouter()


class KnowledgeIn(BaseModel):
    question: str
    answer: str
    category: str = "general"


class KnowledgeOut(KnowledgeIn):
    id: int

    class Config:
        from_attributes = True


@router.get("/knowledge", response_model=list[KnowledgeOut])
def list_knowledge(db: Session = Depends(get_db)):
    return db.query(KnowledgeItem).order_by(KnowledgeItem.id).all()


@router.post("/knowledge", response_model=KnowledgeOut)
def add_knowledge(data: KnowledgeIn, db: Session = Depends(get_db)):
    item = KnowledgeItem(**data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/knowledge/{item_id}")
def delete_knowledge(item_id: int, db: Session = Depends(get_db)):
    item = db.query(KnowledgeItem).get(item_id)
    if not item:
        raise HTTPException(404, "Not found")
    db.delete(item)
    db.commit()
    return {"ok": True}
