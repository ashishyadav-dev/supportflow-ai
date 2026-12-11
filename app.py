import os
from contextlib import asynccontextmanager
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import List,Optional
from agent import run_triage_agent
from database import Order, SessionLocal, Ticket, User, get_db, init_db
from schema import OrderResponse, TicketCreate, TicketResponse, TicketPriority, TicketStatus, TicketUpdate, StatsResponse
from security import verify_admin
from enum import Enum


def _seed_if_empty(db: Session) -> dict | None:
    if db.query(User).first():
        return None

    u1 = User(name="Ashish Kumar", email="ashish@example.com")
    u2 = User(name="Rahul Sharma", email="rahul@example.com")
    db.add_all([u1, u2])
    db.flush()

    orders = [
        Order(user_id=u1.id, item_name="Mechanical Keyboard", amount=499.0, payment_status="failed_debited", delivery_status="cancelled"),
        Order(user_id=u1.id, item_name="Sony Headphones", amount=2999.0, payment_status="paid", delivery_status="shipped"),
        Order(user_id=u2.id, item_name="USB-C Cable", amount=299.0, payment_status="paid", delivery_status="processing"),
    ]
    db.add_all(orders)
    db.commit()

    return {
        "message": "Seeded 2 users and 3 orders successfully!",
        "users": [{"id": u1.id, "name": u1.name}, {"id": u2.id, "name": u2.name}],
        "orders": [{"id": o.id, "item": o.item_name, "amount": o.amount, "payment": o.payment_status} for o in orders],
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        _seed_if_empty(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="SupportFlow AI — SaaS Support & Triage API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/ui", include_in_schema=False)
def serve_frontend():
    return FileResponse(os.path.join(os.path.dirname(__file__), "index.html"))


@app.get("/", status_code=status.HTTP_200_OK)
def home():
    return {"message": "SupportFlow AI is running", "status": "OK"}


@app.post("/demo/seed", status_code=status.HTTP_201_CREATED)
def seed_demo_data(db: Session = Depends(get_db)):
    seeded = _seed_if_empty(db)
    if seeded is None:
        return {"message": "Demo data already exists!"}
    return seeded


@app.post("/tickets", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_ticket(data: TicketCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == data.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)

    if data.order_id is not None:
        order = db.query(Order).filter(Order.id == data.order_id).first()
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        if order.user_id != data.user_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order does not belong to this user")

    new_ticket = Ticket(
        user_id=data.user_id,
        order_id=data.order_id,
        message=data.message,
    )
    db.add(new_ticket)
    db.commit()
    db.refresh(new_ticket)
    background_tasks.add_task(run_triage_agent, new_ticket.id)
    return new_ticket

@app.get("/tickets/{ticket_id}", response_model=TicketResponse, status_code=status.HTTP_200_OK)
def get_ticket(ticket_id:int,db: Session = Depends(get_db)):
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="No ticket found")
    return ticket


@app.get("/users/{user_id}/tickets", response_model=List[TicketResponse], status_code=status.HTTP_200_OK)
def get_user_tickets(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return db.query(Ticket).filter(Ticket.user_id == user_id).order_by(Ticket.id.desc()).all()

@app.get("/orders/{order_id}",response_model=OrderResponse,status_code=status.HTTP_200_OK)
def get_order_details(order_id:int,db:Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order

@app.get("/tickets",response_model=List[TicketResponse],status_code=status.HTTP_200_OK)
def get_all_tickets(
    status: Optional[TicketStatus] = None,
    priority: Optional[TicketPriority] = None,
    need_human: Optional[bool] = None,
    db: Session = Depends(get_db),
    _:str = Depends(verify_admin)
):
    query = db.query(Ticket)
    if status is not None:
        query = query.filter(Ticket.status == status.value)
    if priority is not None:
        query = query.filter(Ticket.priority == priority.value)
    if need_human is not None:
        query = query.filter(Ticket.needs_human == need_human)

    return query.all()


@app.patch("/tickets/{ticket_id}", response_model=TicketResponse, status_code=status.HTTP_200_OK)
def update_ticket(
    ticket_id: int,
    data: TicketUpdate,
    db: Session = Depends(get_db),
    _: str = Depends(verify_admin),
):
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if isinstance(value, Enum):
            value = value.value
        setattr(ticket, key, value)

    db.commit()
    db.refresh(ticket)
    return ticket

@app.get("/stats", response_model=StatsResponse, status_code=status.HTTP_200_OK)
def get_stats(db: Session = Depends(get_db), _: str = Depends(verify_admin)):
    total = db.query(Ticket).count()
    auto_resolved = db.query(Ticket).filter(Ticket.status == "auto_resolved").count()
    escalated = db.query(Ticket).filter(Ticket.status == "escalated").count()
    open_tickets = db.query(Ticket).filter(Ticket.status == "open").count()
    rate = round((auto_resolved / total) * 100, 2) if total > 0 else 0.0

    return StatsResponse(
        total_tickets=total,
        auto_resolved=auto_resolved,
        escalated=escalated,
        open_tickets=open_tickets,
        auto_resolve_rate_percent=rate,
    )