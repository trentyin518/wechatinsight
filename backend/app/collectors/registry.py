"""数据源适配器注册表（V1.1 自建优先 + 可插拔 vendor）。

业务层通过 ``resolve(source_type)`` 获取适配器，实现“更换/新增来源无需改业务代码”。

- 自建来源（默认）：``public_sources`` / ``official_authorized`` / ``operator_import`` /
  ``partner_import``，按需懒加载具体适配器，未实现/未配置时显式“未启用”。
- vendor 采集通道：``xmedi`` / ``qovia``，**默认关闭**、仅作 acquisition channel，
  通过 ``vendor_sources.build_vendor_adapter`` 懒加载，输出统一内部结构后由
  ``services.vendor_bridge`` 写入自建模型（不改变核心数据模型）。
"""
from __future__ import annotations

import importlib
from collections.abc import Callable

from app.collectors.base import DataProvider, DataProviderError

# source_type -> "module:Class"（延迟 import，避免包加载期强依赖）
_BUILTIN_FACTORIES: dict[str, str] = {
    "public_sources": "app.collectors.public_sources.adapter:PublicSourceAdapter",
    "official_authorized": "app.collectors.official_authorized.adapter:OfficialAuthorizedAdapter",
    "operator_import": "app.collectors.operator_import.adapter:OperatorImportAdapter",
    "partner_import": "app.collectors.partner_import.adapter:PartnerImportAdapter",
}

# 第三方采集通道（non-default，需显式启用；仅作采集通道，不改变核心数据模型）。
_VENDOR_SOURCES: frozenset[str] = frozenset({"xmedi", "qovia"})

_REGISTRY: dict[str, Callable[[], DataProvider]] = {}


class UnknownSourceError(KeyError):
    """请求了一个完全未知、未注册的数据来源。"""


def register(source: str, factory: Callable[[], DataProvider]) -> None:
    _REGISTRY[source] = factory


def is_vendor_source(source: str) -> bool:
    return source in _VENDOR_SOURCES


def _load_builtin(path: str) -> DataProvider:
    module_path, _, attr = path.partition(":")
    module = importlib.import_module(module_path)
    cls = getattr(module, attr)
    return cls()


def _load_vendor(vendor: str) -> DataProvider:
    from app.collectors.vendor_sources.adapter import build_vendor_adapter

    return build_vendor_adapter(vendor)


def resolve(source: str) -> DataProvider:
    """解析某个来源的适配器实例。

    未知来源显式报 ``UnknownSourceError``；已知但未实现/未配置返回“未启用”。
    vendor 来源（xmedi/qovia）走懒加载的 vendor 适配器（默认关闭，需显式启用）。
    """
    factory = _REGISTRY.get(source)
    if factory is not None:
        return factory()

    if source in _VENDOR_SOURCES:
        try:
            return _load_vendor(source)
        except Exception as exc:  # provider 未配置/无法构建
            raise DataProviderError(f"vendor 来源 {source} 未启用/未配置") from exc

    builtin = _BUILTIN_FACTORIES.get(source)
    if builtin is None:
        raise UnknownSourceError(f"未注册的数据来源: {source}")
    try:
        return _load_builtin(builtin)
    except Exception as exc:
        raise DataProviderError(f"数据来源 {source} 未启用/未实现") from exc


def available_sources() -> list[str]:
    return sorted(set(_REGISTRY) | set(_BUILTIN_FACTORIES) | _VENDOR_SOURCES)


# 兼容既有命名
registered_sources = available_sources
