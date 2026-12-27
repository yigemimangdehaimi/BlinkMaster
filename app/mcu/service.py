"""McuDevOps coordinator service delegating to app.mcu submodules."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.env_manager import EnvironmentManager
from app.mcu.elf_and_build import (
    build_minimal_arm_elf_fixture,
    parse_elf_symbols,
    parse_gcc_diagnostics,
    parse_map_memory,
    run_mcu_build,
)
from app.mcu.flash_and_watch import (
    decode_hardfault,
    flash_firmware_pipeline,
    list_debug_probes,
    run_live_watch,
)
from app.mcu.svd_catalog import SvdInspector
from app.serial_hub import SerialHub


class McuDevOps:
    def __init__(self, env: EnvironmentManager, serial_hub: SerialHub) -> None:
        self.env = env
        self.serial_hub = serial_hub
        self.last_build_info: dict[str, Any] | None = None
        self._svd = SvdInspector()

    @staticmethod
    def parse_gcc_diagnostics(output: str) -> list[dict[str, Any]]:
        return parse_gcc_diagnostics(output)

    @staticmethod
    def parse_map_memory(map_text: str, flash_total_kb: int = 1024, ram_total_kb: int = 128) -> dict[str, Any]:
        return parse_map_memory(map_text, flash_total_kb=flash_total_kb, ram_total_kb=ram_total_kb)

    @staticmethod
    def build_minimal_arm_elf_fixture() -> bytes:
        return build_minimal_arm_elf_fixture()

    @staticmethod
    def parse_elf_symbols(elf_source: Path | str | bytes, flash_total_kb: int = 1024, ram_total_kb: int = 128) -> dict[str, Any]:
        return parse_elf_symbols(elf_source, flash_total_kb=flash_total_kb, ram_total_kb=ram_total_kb)

    def list_debug_probes(self) -> dict[str, Any]:
        return list_debug_probes(self.env)

    def decode_hardfault(
        self,
        pc: str = "0x08001234",
        lr: str = "0x08001180",
        cfsr: str = "0x00008200",
        hfsr: str = "0x40000000",
        bfar: str = "0x00000004",
        elf_path: str | None = None,
    ) -> dict[str, Any]:
        return decode_hardfault(self.env, self.last_build_info, pc=pc, lr=lr, cfsr=cfsr, hfsr=hfsr, bfar=bfar, elf_path=elf_path)

    def run_build(self, project_dir: str) -> dict[str, Any]:
        res = run_mcu_build(self.env, project_dir)
        if res.get("mode") != "toolchain_missing":
            self.last_build_info = res
        return res

    def flash_firmware(self, target: str = "STM32F407VG", firmware_path: str | None = None) -> dict[str, Any]:
        return flash_firmware_pipeline(self.env, self.serial_hub, self.last_build_info, target=target, firmware_path=firmware_path)

    def simulate_flash_with_lock(self, target: str = "STM32F407VG") -> dict[str, Any]:
        return self.flash_firmware(target=target)

    def live_watch(
        self,
        action: str = "sample",
        variables: list[str] | None = None,
        var_name: str | None = None,
        value: float | None = None,
        samples_count: int = 8,
        interval_ms: int = 25,
    ) -> dict[str, Any]:
        return run_live_watch(self.env, self.serial_hub, self.last_build_info, action=action, variables=variables, var_name=var_name, value=value, samples_count=samples_count, interval_ms=interval_ms)

    def inspect_svd(self, peripheral: str = "SCB", register: str | None = None, hex_value: str | None = None) -> dict[str, Any]:
        return self._svd.inspect_svd(peripheral=peripheral, register=register, hex_value=hex_value)
