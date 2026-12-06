"""第三方供应商作为可插拔采集通道（V1.1：vendor 仅作 acquisition channel）。

把既有 ``WeChatProvider``（xmedi / qovia）包装成统一的 ``DataProvider``，其输出经
``services.vendor_bridge`` 写入自建数据模型。第三方不再是产品数据模型本身。
"""

from app.collectors.vendor_sources.adapter import VendorCollectorAdapter, build_vendor_adapter

__all__ = ["VendorCollectorAdapter", "build_vendor_adapter"]
