"""Safe Software FME Hub package for Mailwoman offline address intelligence."""

from mailwoman_fme.client import (
    DEFAULT_BASE_URL,
    DEFAULT_TIMEOUT_SECONDS,
    MailwomanAPIError,
    MailwomanClient,
    MailwomanError,
    MailwomanTransportError,
    MailwomanValidationError,
)
from mailwoman_fme.feature import (
    FMEFeatureProtocol,
    InMemoryFeature,
    PointGeometry,
    create_point,
)
from mailwoman_fme.transformer import (
    OUTPUT_ATTRIBUTES,
    OUTPUT_PORT,
    REJECTED_PORT,
    VALID_OPERATIONS,
    MailwomanTransformer,
)

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_BASE_URL",
    "DEFAULT_TIMEOUT_SECONDS",
    "FMEFeatureProtocol",
    "InMemoryFeature",
    "MailwomanAPIError",
    "MailwomanClient",
    "MailwomanError",
    "MailwomanTransformer",
    "MailwomanTransportError",
    "MailwomanValidationError",
    "OUTPUT_ATTRIBUTES",
    "OUTPUT_PORT",
    "PointGeometry",
    "REJECTED_PORT",
    "VALID_OPERATIONS",
    "__version__",
    "create_point",
]
