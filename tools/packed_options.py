# SPDX-License-Identifier: EUPL-1.2
"""Explicit operator-owned packed backend selection; no automatic fallback."""
HIP_FIELDS = ("backend", "packed_kernel", "device_weight_payload_bytes",
              "device_workspace_bytes", "device_budget_bytes", "hip_device",
              "hip_architecture", "hip_runtime_version", "hip_driver_version")


def packed_args(packed, kernel="scalar", hip_device=None, hip_budget_mib=None):
    if kernel not in ("scalar", "avx2", "hip") or (not packed and kernel != "scalar"):
        raise ValueError("packed kernel requires packed model")
    if kernel == "hip":
        if (type(hip_device) is not int or not 0 <= hip_device <= 255
                or type(hip_budget_mib) is not int or not 1 <= hip_budget_mib <= 4096):
            raise ValueError("HIP requires explicit device 0..255 and budget 1..4096 MiB")
        return ["--packed-kernel=hip", f"--hip-device={hip_device}", f"--hip-budget-mib={hip_budget_mib}"]
    if hip_device is not None or hip_budget_mib is not None:
        raise ValueError("HIP options require HIP kernel")
    return ["--packed-kernel=" + kernel] if packed else []


def verify_hip_result(info, device, budget_mib):
    """Reject silent CPU substitution and inconsistent physical accounting."""
    budget = budget_mib * 1024 * 1024
    if (info.get("backend") != "hip-ggml-hybrid-reference"
            or info.get("packed_kernel") != "hip-gfx1151"
            or info.get("hip_architecture") != "gfx1151"
            or type(info.get("hip_device")) is not int or info["hip_device"] != device
            or type(info.get("device_budget_bytes")) is not int or info["device_budget_bytes"] != budget
            or any(type(info.get(k)) is not int or info[k] <= 0 for k in
                   ("device_weight_payload_bytes", "device_workspace_bytes", "hip_runtime_version", "hip_driver_version"))
            or info["device_weight_payload_bytes"] + info["device_workspace_bytes"] > budget
            or type(info.get("weight_payload_bytes")) is not int
            or info["device_weight_payload_bytes"] > info["weight_payload_bytes"]):
        raise ValueError("HIP backend/accounting mismatch")
    return {key: info[key] for key in HIP_FIELDS}
