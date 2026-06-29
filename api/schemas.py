"""
Pydantic request/response models for the analytical API.
"""

from typing import Optional

from pydantic import BaseModel, Field


class TopProduct(BaseModel):
    term: str = Field(..., description="A frequently mentioned word, extracted from message text")
    mentions: int = Field(..., description="Number of distinct messages containing this term")


class TopProductsResponse(BaseModel):
    limit: int
    results: list[TopProduct]


class DailyActivity(BaseModel):
    date: str = Field(..., description="Calendar date (YYYY-MM-DD)")
    message_count: int


class ChannelActivityResponse(BaseModel):
    channel_name: str
    total_messages: int
    total_media_messages: int
    total_views: int
    total_forwards: int
    first_message_date: Optional[str] = None
    last_message_date: Optional[str] = None
    avg_views_per_message: float
    recent_activity: list[DailyActivity] = Field(
        ..., description="Message counts per day, most recent 30 days of activity in the data"
    )


class MessageSearchResult(BaseModel):
    message_id: int
    channel_name: str
    message_date: str
    message_text: str
    views: int
    forwards: int


class MessageSearchResponse(BaseModel):
    query: str
    limit: int
    count: int
    results: list[MessageSearchResult]


class VisualContentByChannel(BaseModel):
    channel_name: str
    total_images: int
    promotional: int
    product_display: int
    lifestyle: int
    other: int


class VisualContentResponse(BaseModel):
    total_images_analyzed: int
    by_category: dict[str, int]
    by_channel: list[VisualContentByChannel]
