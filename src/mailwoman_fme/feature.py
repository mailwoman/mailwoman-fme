"""Duck-typed FME feature protocol and pure-Python geometry helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class FMEFeatureProtocol(Protocol):
    """Minimal subset of ``fmeobjects.FMEFeature`` used by MailwomanTransformer."""

    def getAttribute(self, attr_name: str) -> Any:
        """Return the value of ``attr_name``, or ``None`` if absent."""

    def setAttribute(self, attr_name: str, value: Any) -> None:
        """Set ``attr_name`` to ``value`` on the feature."""

    def setGeometry(self, geometry: Any) -> None:
        """Replace the feature geometry with ``geometry``."""


@dataclass(frozen=True)
class PointGeometry:
    """Pure-Python 2D/3D point geometry compatible with FMEPoint's accessors."""

    x: float
    y: float
    z: float | None = None

    def getX(self) -> float:
        """Return the X (longitude) coordinate."""
        return self.x

    def getY(self) -> float:
        """Return the Y (latitude) coordinate."""
        return self.y

    def getXYZ(self) -> tuple[float, float, float]:
        """Return an ``(x, y, z)`` coordinate tuple."""
        return (self.x, self.y, 0.0 if self.z is None else self.z)


def create_point(lon: float, lat: float) -> Any:
    """Create an ``fmeobjects.FMEPoint(lon, lat)`` inside FME, or ``PointGeometry`` outside."""
    lon_f = float(lon)
    lat_f = float(lat)
    try:
        import fmeobjects  # type: ignore[import-not-found]

        return fmeobjects.FMEPoint(lon_f, lat_f)
    except ImportError:
        return PointGeometry(x=lon_f, y=lat_f)


class InMemoryFeature:
    """In-memory duck-typed stand-in for ``fmeobjects.FMEFeature``."""

    def __init__(
        self,
        attributes: dict[str, Any] | None = None,
        *,
        geometry: Any = None,
        coord_sys: str = "",
    ) -> None:
        self._attributes: dict[str, Any] = dict(attributes or {})
        self._geometry: Any = geometry
        self._coord_sys: str = coord_sys

    def getAttribute(self, attr_name: str) -> Any:
        """Return the stored attribute value or ``None`` when absent."""
        return self._attributes.get(attr_name)

    def setAttribute(self, attr_name: str, value: Any) -> None:
        """Store an attribute value on the feature."""
        self._attributes[attr_name] = value

    def removeAttribute(self, attr_name: str) -> None:
        """Remove an attribute from the feature if present."""
        self._attributes.pop(attr_name, None)

    def getAllAttributeNames(self) -> list[str]:
        """Return all attribute names currently stored on the feature."""
        return list(self._attributes.keys())

    def getGeometry(self) -> Any:
        """Return the current geometry object, or ``None``."""
        return self._geometry

    def setGeometry(self, geometry: Any) -> None:
        """Assign a new geometry object to the feature."""
        self._geometry = geometry

    def getCoordSys(self) -> str:
        """Return the coordinate system name (for example, ``LL84``)."""
        return self._coord_sys

    def setCoordSys(self, coord_sys: str) -> None:
        """Set the coordinate system name."""
        self._coord_sys = coord_sys

    def getCoordinate(self, index: int = 0) -> tuple[float, float] | tuple[float, float, float]:
        """Return vertex ``index`` from a point geometry."""
        if index != 0 or self._geometry is None:
            raise IndexError("feature has no point geometry coordinate at requested index")
        if hasattr(self._geometry, "getXYZ"):
            x, y, z = self._geometry.getXYZ()
            return (float(x), float(y), float(z))
        if hasattr(self._geometry, "getX") and hasattr(self._geometry, "getY"):
            return (float(self._geometry.getX()), float(self._geometry.getY()))
        raise TypeError("unsupported geometry type")
