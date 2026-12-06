"""V1.1 去第三方默认：vendor 供应商默认关闭、需显式开启。

直接校验 registry 的来源可用性判定（不触达 DB / 网络 / get_settings）。
"""

from __future__ import annotations

from types import SimpleNamespace

from app.providers import registry


def _settings(**overrides):
    base = {
        "qovia_api_key": "key",
        "xmedi_api_key": "key",
        "vendor_collection_enabled": False,
        "provider_order": (),
        "default_provider": "mock",
        "is_production": False,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_vendor_disabled_by_default_even_with_keys():
    settings = _settings()
    assert registry._is_configured("xmedi", settings) is False
    assert registry._is_configured("qovia", settings) is False


def test_vendor_enabled_via_global_flag():
    settings = _settings(vendor_collection_enabled=True)
    assert registry._is_configured("xmedi", settings) is True
    assert registry._is_configured("qovia", settings) is True


def test_vendor_enabled_only_when_listed_in_order():
    settings = _settings(provider_order=("xmedi",))
    assert registry._is_configured("xmedi", settings) is True
    # 仅显式列出 xmedi，qovia 仍关闭
    assert registry._is_configured("qovia", settings) is False


def test_vendor_requires_key_even_when_opted_in():
    settings = _settings(vendor_collection_enabled=True, xmedi_api_key="")
    assert registry._is_configured("xmedi", settings) is False


def test_mock_configured_outside_production():
    assert registry._is_configured("mock", _settings()) is True


def test_mock_disabled_in_production():
    assert registry._is_configured("mock", _settings(is_production=True)) is False
