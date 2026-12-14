from types import MappingProxyType

from .composition import loading, wt, wv
from .deposition import (
    basis,
    predicted_basis,
    predicted_mass,
    thickness,
    void,
    weighed_mass,
)
from .jet import field, ratio
from .readiness import active, readiness
from .wetting import delta, entry, head, ramp

MODELS = MappingProxyType(
    {
        m.card.id: m
        for m in (
            loading,
            wt,
            wv,
            active,
            readiness,
            field,
            ratio,
            predicted_mass,
            weighed_mass,
            predicted_basis,
            basis,
            thickness,
            void,
            entry,
            head,
            ramp,
            delta,
        )
    }
)
