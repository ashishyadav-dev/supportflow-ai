from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class TicketStatus(str, Enum):
    open = "open"
    auto_resolved = "auto_resolved"
    escalated = "escalated"
    closed = "closed"


class TicketPriority(str, Enum):
    low = "LOW"
    medium = "MEDIUM"
    high = "HIGH"


class TicketCategory(str, Enum):
    payment_issue = "payment_issue"
    delivery_delay = "delivery_delay"
    refund_request = "refund_request"
    general_query = "general_query"


class TicketCreate(BaseModel):
    user_id: int = Field(..., gt=0, description="ID of the customer submitting the ticket")
    order_id: Optional[int] = Field(default=None, gt=0, description="Optional related order ID")
    message: str = Field(..., min_length=10, description="Customer complaint or query")


class TicketUpdate(BaseModel):
    status: Optional[TicketStatus] = None
    priority: Optional[TicketPriority] = None
    ai_reply: Optional[str] = None
    needs_human: Optional[bool] = None


class TicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    order_id: Optional[int]
    message: str
    category: Optional[str]
    priority: str
    status: str
    ai_reply: Optional[str]
    needs_human: bool
    created_at: datetime


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    item_name: str
    amount: float
    payment_status: str
    delivery_status: str


class StatsResponse(BaseModel):
    total_tickets: int
    auto_resolved: int
    escalated: int
    open_tickets: int
    auto_resolve_rate_percent: float