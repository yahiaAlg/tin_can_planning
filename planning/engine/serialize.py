import json
from dataclasses import asdict, is_dataclass
from decimal import Decimal

from django.core.serializers.json import DjangoJSONEncoder


def jsonable(obj):
    """Dataclasses / Decimals / tuples -> plain JSON types (Decimal as string)."""
    if is_dataclass(obj) and not isinstance(obj, type):
        obj = asdict(obj)
    return json.loads(json.dumps(obj, cls=DjangoJSONEncoder, default=str))
