
from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl, ConfigDict, computed_field


# Create short URL
class URLCreate(BaseModel):
    original_url: HttpUrl
    workspace_id: int
    custom_alias: str | None = Field(
        default=None,
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_-]+$"
    )
    expires_at: datetime | None = None
    rate_limit_enabled: bool = False
    max_requests: int = Field(default=10, gt=0, le=10000)
    rate_limit_window: int = Field(default=60, gt=0, le=86400)


# Update URL
class URLUpdate(BaseModel):
    original_url: HttpUrl | None = None
    is_active: bool | None = None
    expires_at: datetime | None = None
    rate_limit_enabled: bool = False
    max_requests: int = Field(default=10, gt=0, le=10000)
    rate_limit_window: int = Field(default=60, gt=0, le=86400)


# URL status update
class URLStatusUpdate(BaseModel):
    is_active: bool


# URL response
class URLResponse(BaseModel):
    id: int
    uid: str
    original_url: str
    workspace_id: int
    user_id: int
    tenant_id: int
    is_custom_alias: bool
    clicks_count: int
    is_active: bool
    expires_at: datetime | None
    rate_limit_enabled: bool = Field(validation_alias="rate_limit_en")
    max_requests: int
    rate_limit_window: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def qr_code_url(self) -> str:
        return f"/urls/{self.uid}/qr"


URLOut = URLResponse


class URLList(BaseModel):
    total: int
    page: int
    limit: int
    urls: list[URLOut]


# URL click response
class URLClickResponse(BaseModel):
    id: int
    url_id: int
    clicked_at: datetime
    referrer: str | None
    user_agent: str | None
    country_code: str | None

    model_config = ConfigDict(from_attributes=True)


class URLAnalytics(BaseModel):
    url_id: int
    total_clicks: int
    clicks: list[URLClickResponse]


# URL analytics response
class URLAnalyticsResponse(BaseModel):
    url_id: int
    uid: str
    original_url: str
    clicks_count: int
    total_clicks: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
from enum import Enum


class ReportStatusEnum(str, Enum):
    queued = "queued"
    running = "running"
    ready = "ready"
    failed = "failed"


class ReportResponse(BaseModel):
    id: int
    status: ReportStatusEnum
    created_at: datetime
    completed_at: datetime | None
    expires_at: datetime | None
    error_message: str | None

    model_config = ConfigDict(from_attributes=True)


class ReportDownloadResponse(BaseModel):
    download_url: str
    expires_at: datetime