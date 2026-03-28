"""
POST /subscribe — email opt-in for regulatory alerts.
"""
from fastapi import APIRouter
from schemas import SubscribeRequest, SubscribeResponse

router = APIRouter()


@router.post("/", response_model=SubscribeResponse)
async def subscribe(req: SubscribeRequest):
    # TODO: integrate SendGrid using SENDGRID_API_KEY from .env
    print(f"[subscribe] New subscriber: {req.email}, categories: {req.categories}")
    return SubscribeResponse(message=f"Subscribed {req.email} successfully.")
