import tomllib
from pathlib import Path
from typing import Any

import msgspec
import structlog
import structlog_gcp
from structlog.processors import JSONRenderer


def _serialize_json(
    obj: Any,
    *,
    default: msgspec.json._EncHookSig,  # pyright: ignore[reportPrivateUsage]
):
    return msgspec.json.encode(obj, enc_hook=default)


_pyproject_path = Path(__file__).resolve().parent.parent / 'pyproject.toml'
assert _pyproject_path.is_file()
with _pyproject_path.open('rb') as f:
    _pyproject_cfg = tomllib.load(f)


_processors = list(
    structlog_gcp.build_processors(
        service=_pyproject_cfg['project']['name'], version=_pyproject_cfg['project']['version']
    )
)
for _i in range(len(_processors) - 1, -1, -1):
    if isinstance((_processors[_i]), JSONRenderer):
        _processors[_i] = JSONRenderer(serializer=_serialize_json)
        break


structlog.configure(processors=_processors, logger_factory=structlog.BytesLoggerFactory())

logger = structlog.stdlib.get_logger()
