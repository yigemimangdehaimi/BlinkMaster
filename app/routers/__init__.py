"""Router registration package for BlinkMaster FastAPI backend."""
from __future__ import annotations

from fastapi import FastAPI

from app.core_container import BlinkMasterCore
from app.routers.ai_mcp_squad import create_ai_mcp_squad_router
from app.routers.ide_routes import create_ide_router
from app.routers.mcu_eda_sim import create_mcu_eda_sim_router
from app.routers.serial_telemetry import create_serial_telemetry_router
from app.routers.system_settings import create_system_settings_router


def register_routers(app: FastAPI, core: BlinkMasterCore) -> None:
    app.include_router(create_system_settings_router(core))
    app.include_router(create_ide_router(core))
    app.include_router(create_serial_telemetry_router(core))
    app.include_router(create_mcu_eda_sim_router(core))
    app.include_router(create_ai_mcp_squad_router(core))
