# SPDX-License-Identifier: GPL-3.0-only
"""Allow-listed built-in widgets for image-first Founder surfaces."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional


def _env_true(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _development_mode() -> bool:
    runtime_mode = os.environ.get("VELVET_RUNTIME_MODE", "").strip().lower()
    return _env_true("VELVET_INTERFACE_DEVELOPMENT") or runtime_mode.startswith("development")


def resolve_builtin_widget(
    widget_id: str,
    *,
    eleanor_executable: Optional[Path] = None,
    eleanor_project: Optional[Path] = None,
    modules_root: Optional[Path] = None,
    development_mode: Optional[bool] = None,
    velour_web_executable: Optional[Path] = None,
    velour_search_endpoint: Optional[str] = None,
    velour_allow_loopback_search: Optional[bool] = None,
    velour_federated_executable: Optional[Path] = None,
    velour_library_root: Optional[Path] = None,
    velour_kiwix_endpoint: Optional[str] = None,
) -> Optional[Any]:
    """Return one trusted built-in QWidget for an exact allow-listed ID.

    Surface manifests cannot name Python modules or commands. They may only
    request IDs in this registry. Founder widgets are backed by read-only
    evidence seams; manifests never acquire hardware handles or authority.
    """

    allowed = {
        "temperance_emergency_guide",
        "climate_environment_status",
        "lighting_context_status",
        "forge_engineering_design",
        "forge_module_lab",
        "forge_test_bench",
        "velour_web_research",
        "velour_archive_search",
    }
    if widget_id not in allowed:
        return None

    if widget_id == "temperance_emergency_guide":
        from velvet_interface.surfaces.pyqt.emergency_guide import QtEmergencyGuide

        return QtEmergencyGuide()

    if widget_id == "velour_archive_search":
        from velvet_interface.surfaces.pyqt.archive_search_widget import (
            QtArchiveSearchWidget,
        )
        from velvet_interface.velour_search_bridge import VelourSearchBridge

        executable = Path(
            velour_federated_executable
            if velour_federated_executable is not None
            else os.environ.get(
                "VELVET_VELOUR_FEDERATED_EXECUTABLE",
                str(Path.home() / ".local/bin/velour-search"),
            )
        ).expanduser()
        library_root = Path(
            velour_library_root
            if velour_library_root is not None
            else os.environ.get("VELVET_VELOUR_LIBRARY_ROOT", "/srv/velvet/library")
        ).expanduser()
        kiwix_endpoint = str(
            velour_kiwix_endpoint
            if velour_kiwix_endpoint is not None
            else os.environ.get("VELVET_VELOUR_KIWIX_ENDPOINT", "")
        ).strip()
        web_endpoint = str(
            velour_search_endpoint
            if velour_search_endpoint is not None
            else os.environ.get("VELVET_VELOUR_SEARCH_ENDPOINT", "")
        ).strip()
        allow_loopback = (
            _env_true("VELVET_VELOUR_SEARCH_ALLOW_LOOPBACK")
            if velour_allow_loopback_search is None
            else bool(velour_allow_loopback_search)
        )
        bridge = VelourSearchBridge(
            executable,
            library_root,
            kiwix_endpoint=kiwix_endpoint,
            web_endpoint=web_endpoint,
            allow_loopback_web=allow_loopback,
        )
        return QtArchiveSearchWidget(search_provider=bridge.search)

    if widget_id == "velour_web_research":
        from velvet_interface.surfaces.pyqt.web_research_widget import (
            QtWebResearchWidget,
        )

        endpoint = str(
            velour_search_endpoint
            if velour_search_endpoint is not None
            else os.environ.get("VELVET_VELOUR_SEARCH_ENDPOINT", "")
        ).strip()
        if not endpoint:
            return QtWebResearchWidget()

        from velvet_interface.velour_web_bridge import VelourWebBridge

        executable = Path(
            velour_web_executable
            if velour_web_executable is not None
            else os.environ.get(
                "VELVET_VELOUR_WEB_EXECUTABLE",
                str(Path.home() / "velvet/.venvs/velour/bin/velour-web"),
            )
        ).expanduser()
        allow_loopback = (
            _env_true("VELVET_VELOUR_SEARCH_ALLOW_LOOPBACK")
            if velour_allow_loopback_search is None
            else bool(velour_allow_loopback_search)
        )
        bridge = VelourWebBridge(
            executable,
            endpoint,
            allow_loopback_endpoint=allow_loopback,
        )
        return QtWebResearchWidget(
            search_provider=bridge.search,
            document_provider=bridge.fetch,
        )

    if widget_id in {"climate_environment_status", "lighting_context_status"}:
        body_snapshot = Path(
            os.environ.get("VELVET_BODY_SNAPSHOT_PATH", "/run/velvet/body-state.json")
        ).expanduser()
        if widget_id == "climate_environment_status":
            from velvet_interface.surfaces.pyqt.climate_status_widget import (
                QtClimateStatusWidget,
            )

            return QtClimateStatusWidget(body_snapshot)

        from velvet_interface.surfaces.pyqt.lighting_context_widget import (
            QtLightingContextWidget,
        )

        return QtLightingContextWidget(body_snapshot)

    from velvet_interface.eleanor_bridge import EleanorBridge
    from velvet_interface.forge_workspace_bridges import (
        EngineeringDesignBridge,
        ModuleLabBridge,
        TestBenchBridge,
    )
    from velvet_interface.surfaces.pyqt.forge_workspace_widget import (
        QtForgeWorkspaceWidget,
    )

    development = _development_mode() if development_mode is None else bool(development_mode)
    if widget_id == "forge_module_lab":
        resolved_modules_root = Path(
            modules_root
            if modules_root is not None
            else os.environ.get(
                "VELVET_MODULES_ROOT",
                str(Path.home() / "velvet/Modules"),
            )
        ).expanduser()
        bridge = ModuleLabBridge(resolved_modules_root)
        return QtForgeWorkspaceWidget(
            "module_lab",
            bridge.snapshot,
            development_mode=development,
        )

    executable = Path(
        eleanor_executable
        if eleanor_executable is not None
        else os.environ.get(
            "VELVET_ELEANOR_EXECUTABLE",
            str(Path.home() / "velvet/.venvs/eleanor/bin/eleanor-engineering"),
        )
    ).expanduser()
    project = Path(
        eleanor_project
        if eleanor_project is not None
        else os.environ.get(
            "VELVET_ELEANOR_PROJECT",
            str(
                Path.home()
                / "velvet/velvet-eleanor-engineering/projects/automotive-interface-io-v0/engineering-project.yaml"
            ),
        )
    ).expanduser()
    eleanor = EleanorBridge(executable, project)
    if widget_id == "forge_engineering_design":
        bridge = EngineeringDesignBridge(eleanor)
        workspace_id = "engineering_design"
    else:
        bridge = TestBenchBridge(eleanor)
        workspace_id = "test_bench"
    return QtForgeWorkspaceWidget(
        workspace_id,
        bridge.snapshot,
        development_mode=development,
    )
