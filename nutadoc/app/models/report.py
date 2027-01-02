"""User-selectable report scope shared by every export renderer."""

from typing import Literal

from pydantic import BaseModel, Field

ReportLanguage = Literal[
    "de", "en", "fr", "es", "it", "pt", "nl", "pl", "cs", "sv", "da", "fi", "el", "ro", "hu", "uk", "tr", "ru", "zh", "hes"
]


class OperationalOptions(BaseModel):
    enabled_rules: list[
        Literal[
            "ha", "uplink", "capacity", "pc_backup", "recovery",
            "secure_boot", "protection_policy", "container_software_encryption",
        ]
    ] = Field(
        default_factory=lambda: ["ha", "uplink", "capacity", "pc_backup", "recovery"]
    )
    min_uplink_members: int = Field(default=2, ge=1, le=8)
    capacity_warning_percent: int = Field(default=80, ge=1, le=99)
    require_recovery_plan: bool = False
    require_protection_policy: bool = False


class ReportOptions(BaseModel):
    hidden_changes: list[tuple[str,str,str]] = Field(default_factory=list)
    masked: bool = False
    extra_masks: list[str] = Field(default_factory=list, max_length=100)

    profile: Literal["compact", "handover", "complete"] = "complete"
    language: ReportLanguage = "de"
    included_sections: list[str] | None = Field(default=None, max_length=40)
    include_topology: bool = True
    include_storage_diagram: bool = True
    # Brand of the customer. Empty values keep the NutaDoc look.
    accent_color: str = Field(default="", pattern=r"^(#[0-9a-fA-F]{6})?$")
    logo_base64: str = Field(default="", max_length=1_400_000)
    word_layout: Literal["standard", "compact", "custom"] = "standard"
    operational: OperationalOptions = Field(default_factory=OperationalOptions)
    drift_ignored_fields: list[str] = Field(default_factory=list, max_length=40)
