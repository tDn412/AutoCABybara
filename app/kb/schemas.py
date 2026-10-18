from pydantic import BaseModel, ConfigDict, Field


class CRFeatures(BaseModel):
    """Đặc trưng ngữ cảnh của một CR, tính bằng code từ hồ sơ; dùng để gom các CR cùng loại khi học từ quyết định của BO."""
    model_config = ConfigDict(frozen=True)

    domain: str = Field(description="Mảng của CR (IP, CNTT, …); UNKNOWN nếu hồ sơ không ghi")
    actions: tuple[str, ...] = Field(description="Loại thao tác trong các lệnh thay đổi, sắp xếp tăng dần")
    node_roles: tuple[str, ...] = Field(description="Vai trò thiết bị (theo DCIM) của các node bị tác động; UNKNOWN nếu không đối chiếu được")
    vendors: tuple[str, ...] = ()
    has_ha_pair: bool = False
    first_time: bool = False

    def bucket_keys(self) -> list[str]:
        return bucket_keys(self)


def bucket_keys(f: "CRFeatures") -> list[str]:
    """Các khoá nhóm của CR, từ chi tiết đến rộng. Một CR thường có vài thao tác và vài vai trò nên thuộc nhiều nhóm cùng lúc:
    `mảng|thao tác|vai trò` cho từng cặp, `mảng|thao tác` cho từng thao tác, rồi `mảng`, rồi `*`.
    Phiếu của BO cho CR được tính vào mọi khoá của CR đó; khi tra thì lấy khoá chi tiết nhất đã có đủ phiếu."""
    actions = f.actions or ("none",)
    roles = f.node_roles or ("UNKNOWN",)
    return ([f"{f.domain}|{a}|{r}" for a in actions for r in roles] + [f"{f.domain}|{a}" for a in actions] + [f.domain, "*"])
