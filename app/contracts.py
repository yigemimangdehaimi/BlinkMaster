"""Pydantic v2 typed contracts for BlinkMaster settings and REST payloads."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EditorSettingsModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    fontSize: int = Field(default=13, ge=10, le=26)
    fontFamily: str = 'Consolas, "Cascadia Code", "Courier New", monospace'
    tabSize: int = Field(default=4, ge=2, le=8)
    wordWrap: str = "off"
    minimap: bool = True
    lineNumbers: str = "on"
    renderWhitespace: str = "selection"
    bracketPairColorization: bool = True
    defaultEncoding: str = "auto"
    createBackupSnapshots: bool = True
    diffSideBySide: bool = True
    showBreadcrumbs: bool = True


class WorkbenchSettingsModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    defaultTreeMode: str = "keil"
    uiFontScale: int = Field(default=100, ge=85, le=120)
    restoreLastWorkspace: bool = True
    defaultBottomTab: str = "scope"
    confirmAcceptAllPatches: bool = False


class AiSettingsModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    temperature: float = Field(default=0.25, ge=0.0, le=1.5)
    maxTokens: int = Field(default=2048, ge=256, le=16384)
    maxToolRounds: int = Field(default=6, ge=1, le=12)
    enableThinkingStream: bool = True
    enableVisionMultimodal: bool = True
    autoInjectSkills: bool = True
    disabledSkills: list[str] = Field(default_factory=list)
    globalSystemPrompt: str = ""
    rolePrompts: dict[str, str] = Field(
        default_factory=lambda: {
            "lead": "",
            "firmware": "",
            "hardware": "",
            "triage": "",
            "vision": "",
        }
    )


class SerialSettingsModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    defaultBaudrate: int = Field(default=921600, ge=9600, le=3000000)
    defaultProtocol: str = "justfloat"
    scopeWindowPoints: int = Field(default=360, ge=120, le=1500)
    autoExperimentAllowed: bool = True
    maxTargetRpmLimit: float = Field(default=3000.0, ge=100.0, le=20000.0)
    udpForwardEnabled: bool = False
    udpForwardHost: str = "127.0.0.1"
    udpForwardPort: int = Field(default=1347, ge=1024, le=65535)


class ToolchainSettingsModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    gccPath: str = ""
    addr2linePath: str = ""
    openocdPath: str = ""
    cubeProgrammerPath: str = ""
    jlcedaPath: str = ""
    altiumX2Path: str = ""
    mcpPreferredPort: int = Field(default=18666, ge=1024, le=65535)


class AppSettingsModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    editor: EditorSettingsModel = Field(default_factory=EditorSettingsModel)
    workbench: WorkbenchSettingsModel = Field(default_factory=WorkbenchSettingsModel)
    ai: AiSettingsModel = Field(default_factory=AiSettingsModel)
    serial: SerialSettingsModel = Field(default_factory=SerialSettingsModel)
    toolchains: ToolchainSettingsModel = Field(default_factory=ToolchainSettingsModel)


def validate_settings_dict(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and dump settings through Pydantic v2 typed schema."""
    return AppSettingsModel.model_validate(raw).model_dump()


# --- REST API Request Contracts (extra="allow" for backwards compatibility) ---

class _ApiModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class SaveFilePayload(_ApiModel):
    path: str
    content: str
    encoding: str | None = None


class OpenFolderPayload(_ApiModel):
    path: str | None = None
    native_dialog: bool = False


class TerminalExecPayload(_ApiModel):
    cmd: str = ""


class RestoreSnapshotPayload(_ApiModel):
    snapshot_id: str
    rel_path: str


class SerialConnectPayload(_ApiModel):
    port: str
    baudrate: int = 921600
    protocol: str = "justfloat"


class SerialSendPayload(_ApiModel):
    cmd: str = ""
    source: str = "user"


class GuardrailPayload(_ApiModel):
    auto_experiment_allowed: bool = True


class ParseStructPayload(_ApiModel):
    code: str = ""


class SettingsUpdatePayload(_ApiModel):
    settings: dict[str, Any] | None = None
    replace_all: bool = False
    reset_key: str | None = None
    squad: dict[str, Any] | None = None


class AiTestConnectionPayload(_ApiModel):
    base_url: str | None = None
    api_key: str | None = None
    role_id: str | None = None


class SkillManagePayload(_ApiModel):
    action: str = "save"
    slug: str = ""
    name: str = ""
    description: str = ""
    body: str = ""
    always_apply: bool = True


class SquadChatPayload(_ApiModel):
    prompt: str = ""
    context: dict[str, Any] | None = None
