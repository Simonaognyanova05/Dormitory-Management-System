from app.db import Base
from app.modules.applications import models as applications_models  # noqa: F401
from app.modules.documents import models as documents_models  # noqa: F401
from app.modules.dormitories import models as dormitories_models  # noqa: F401
from app.modules.extraction import models as extraction_models  # noqa: F401
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.notifications import models as notifications_models  # noqa: F401

metadata = Base.metadata
