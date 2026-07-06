from pydantic import BaseModel, ConfigDict


_announcement_config = ConfigDict(extra="forbid")


class AnnouncementPayload(BaseModel):
    model_config = _announcement_config

    id: str
    title: str
    content: str
    platform: str
    display_type: str
    priority: int
    cover_url: str | None = None
    published_at: str | None = None
    read: bool


class AnnouncementGroupsResponse(BaseModel):
    model_config = _announcement_config

    modal: list[AnnouncementPayload]
    silent: list[AnnouncementPayload]


class AnnouncementReadResponse(BaseModel):
    model_config = _announcement_config

    id: str
    read: bool
