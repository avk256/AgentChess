"""Validated public filters for learning statistics 0.6.1."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Literal, Optional
from pydantic import BaseModel, Field

class Filters(BaseModel):
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    timezone: str = 'UTC'
    topic: Optional[str] = Field(default=None, max_length=200)
    difficulty: Optional[str] = None
    scope: Optional[Literal['first_move','full_line']] = None
    exposure: Literal['all','new','repeat'] = 'all'
    window_size: int = Field(default=20, ge=5, le=100)

    def check(self):
        for name in ('date_from','date_to'):
            d = getattr(self,name)
            if d is not None:
                if d.tzinfo is None or d.utcoffset() is None:
                    raise ValueError('Dates must include UTC offset')
                setattr(self,name,d.astimezone(timezone.utc))
        if self.date_from and self.date_to and self.date_from >= self.date_to:
            raise ValueError('date_from must precede date_to')
        try: ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError): raise ValueError('Invalid timezone')
        if self.difficulty not in (None,'unknown','1','2','3','4','5'):
            raise ValueError('Invalid difficulty')
        return self
