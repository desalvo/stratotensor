# SPDX-License-Identifier: EUPL-1.2
"""Explicit operator-owned packed backend selection; no automatic fallback."""
from gpu_plugins import TARGETS

HIP_FIELDS = ("backend", "packed_kernel", "device_weight_payload_bytes",
              "device_workspace_bytes", "device_budget_bytes", "hip_device",
              "hip_architecture", "hip_runtime_version", "hip_driver_version")


def packed_args(packed, kernel="scalar", hip_device=None, hip_budget_mib=None):
    if kernel not in ("scalar", "avx2", "hip") or (not packed and kernel != "scalar"):
        raise ValueError("packed kernel requires packed model")
    if kernel == "hip":
        if (type(hip_device) is not int or not 0 <= hip_device <= 255
                or type(hip_budget_mib) is not int or not 1 <= hip_budget_mib <= 1048576):
            raise ValueError("HIP requires explicit device 0..255 and budget 1..1048576 MiB")
        return ["--packed-kernel=hip", f"--hip-device={hip_device}", f"--hip-budget-mib={hip_budget_mib}"]
    if hip_device is not None or hip_budget_mib is not None:
        raise ValueError("HIP options require HIP kernel")
    return ["--packed-kernel=" + kernel] if packed else []


CUDA_FIELDS = tuple(field.replace("hip_", "cuda_") for field in HIP_FIELDS)


def verify_hip_result(info, device, budget_mib):
    return verify_gpu_result(info, "hip", "gfx1151", device, budget_mib)


def verify_gpu_result(info, api, arch, device, budget_mib):
    """Require the requested backend, architecture, ordinal and positive allocations."""
    if (api, arch) not in TARGETS:
        raise ValueError("unsupported accelerator")
    budget = budget_mib * 1024 * 1024
    indices = ("device_weight_payload_bytes", "device_workspace_bytes",
               api+"_runtime_version", api+"_driver_version")
    released = info.get("device_only_weight_payload_bytes", 0)
    if (info.get("backend") != api+"-ggml-hybrid-reference"
            or info.get("packed_kernel") != api+"-"+arch
            or info.get(api+"_architecture") != arch
            or type(info.get(api+"_device")) is not int or info[api+"_device"] != device
            or type(info.get("device_budget_bytes")) is not int or info["device_budget_bytes"] != budget
            or any(type(info.get(k)) is not int or info[k] <= 0 for k in indices)
            or type(released) is not int or not 0 <= released <= info["device_weight_payload_bytes"]
            or info["device_weight_payload_bytes"] + info["device_workspace_bytes"] > budget
            or type(info.get("weight_payload_bytes")) is not int
            or info["device_weight_payload_bytes"] > info["weight_payload_bytes"]):
        raise ValueError("GPU backend/accounting mismatch")
    return {key: info[key] for key in (HIP_FIELDS if api == "hip" else CUDA_FIELDS)}
