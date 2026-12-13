from typing import Literal,Optional
from .statistics_models import Filters

class SkillFilters(Filters):
    skill_id: Optional[str]=None
    activity_type: Optional[Literal['recognition','calculation','mating','conversion','defense']]=None
