from pydantic import BaseModel, ConfigDict, Field
from app.text import msg


class CRFeatures(BaseModel):
    """Context features of a CR, computed by code from the CR files; used to group CRs of the same kind when learning from BO decisions."""
    model_config = ConfigDict(frozen=True)

    domain: str = Field(description=msg("kb.schemas.domain_description"))
    actions: tuple[str, ...] = Field(description=msg("kb.schemas.actions_description"))
    node_roles: tuple[str, ...] = Field(description=msg("kb.schemas.node_roles_description"))
    vendors: tuple[str, ...] = ()
    has_ha_pair: bool = False
    first_time: bool = False

    def bucket_keys(self) -> list[str]:
        return bucket_keys(self)


def bucket_keys(f: "CRFeatures") -> list[str]:
    """Bucket keys of a CR, from specific to broad. A CR usually has several operations and roles, so it belongs to several buckets at once:
    `domain|operation|role` for each pair, `domain|operation` for each operation, then `domain`, then `*`.
    A BO vote on a CR counts toward every key of that CR; lookups use the most specific key that has enough votes."""
    actions = f.actions or ("none",)
    roles = f.node_roles or ("UNKNOWN",)
    return ([f"{f.domain}|{a}|{r}" for a in actions for r in roles] + [f"{f.domain}|{a}" for a in actions] + [f.domain, "*"])
