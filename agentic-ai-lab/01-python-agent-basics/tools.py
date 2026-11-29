"""Read-only system health tools for the monitoring agent.

Design: tools return FACTS (numbers) and a deterministic VERDICT (status + reason)
computed by plain Python rules. The LLM only explains; it never decides thresholds.
"""

import psutil
from langchain_core.tools import tool

GB = 1024**3

# --- Thresholds: one place to tune, covered by tests/test_01_tools.py -----------
CPU_LOAD_PER_CORE_WARN = 0.8  # 5-min load / logical cores
CPU_LOAD_PER_CORE_CRIT = 1.2
RAM_AVAILABLE_GB_WARN = 2.0
RAM_AVAILABLE_GB_CRIT = 1.0
SWAP_USED_PERCENT_WARN = 50.0  # only matters when RAM is also getting low...
SWAP_RAM_LOW_GB = 4.0  # ...i.e. available RAM below this
DISK_USED_PERCENT_WARN = 85.0
DISK_USED_PERCENT_CRIT = 95.0


# --- Pure judgement functions (no psutil, easy to unit-test) --------------------
def assess_cpu(load_avg_5min: float, logical_cores: int) -> tuple[str, str]:
    per_core = load_avg_5min / logical_cores
    if per_core > CPU_LOAD_PER_CORE_CRIT:
        return "critical", f"5-min load {load_avg_5min} is {per_core:.2f} per core: CPU overloaded"
    if per_core > CPU_LOAD_PER_CORE_WARN:
        return "warning", f"5-min load {load_avg_5min} is {per_core:.2f} per core: CPU busy"
    return "ok", f"5-min load {load_avg_5min} is {per_core:.2f} per core: plenty of CPU headroom"


def assess_memory(ram_available_gb: float, swap_used_percent: float) -> tuple[str, str]:
    if ram_available_gb < RAM_AVAILABLE_GB_CRIT:
        return "critical", f"only {ram_available_gb} GB RAM available"
    if ram_available_gb < RAM_AVAILABLE_GB_WARN:
        return "warning", f"only {ram_available_gb} GB RAM available"
    if swap_used_percent > SWAP_USED_PERCENT_WARN and ram_available_gb < SWAP_RAM_LOW_GB:
        return "warning", f"swap {swap_used_percent}% used while RAM is getting low ({ram_available_gb} GB)"
    return "ok", (
        f"{ram_available_gb} GB RAM available; swap at {swap_used_percent}% is harmless "
        "because idle pages were moved out and RAM is plentiful"
    )


def assess_disk(used_percent: float) -> tuple[str, str]:
    if used_percent >= DISK_USED_PERCENT_CRIT:
        return "critical", f"disk {used_percent}% used: nearly full"
    if used_percent >= DISK_USED_PERCENT_WARN:
        return "warning", f"disk {used_percent}% used: plan a clean-up"
    return "ok", f"disk {used_percent}% used: enough free space"


# --- Tools the LLM can request ----------------------------------------------------
@tool
def get_cpu_usage() -> dict:
    """Get current CPU utilisation percent, logical core count, 1/5/15-minute load average and a health status."""
    load1, load5, load15 = psutil.getloadavg()
    cores = psutil.cpu_count()
    status, reason = assess_cpu(round(load5, 2), cores)
    return {
        "cpu_percent": psutil.cpu_percent(interval=1),
        "logical_cores": cores,
        "load_avg_1min": round(load1, 2),
        "load_avg_5min": round(load5, 2),
        "load_avg_15min": round(load15, 2),
        "status": status,
        "reason": reason,
    }


@tool
def get_memory_usage() -> dict:
    """Get RAM and swap usage in GB and percent, and a health status."""
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    ram_available_gb = round(vm.available / GB, 1)
    status, reason = assess_memory(ram_available_gb, sw.percent)
    return {
        "ram_total_gb": round(vm.total / GB, 1),
        "ram_available_gb": ram_available_gb,
        "ram_used_percent": vm.percent,
        "swap_used_gb": round(sw.used / GB, 1),
        "swap_used_percent": sw.percent,
        "status": status,
        "reason": reason,
    }


@tool
def get_disk_usage(path: str = "/") -> dict:
    """Get disk usage for a filesystem path (default "/") in GB and percent, and a health status."""
    du = psutil.disk_usage(path)
    status, reason = assess_disk(du.percent)
    return {
        "path": path,
        "total_gb": round(du.total / GB, 1),
        "free_gb": round(du.free / GB, 1),
        "used_percent": du.percent,
        "status": status,
        "reason": reason,
    }


ALL_TOOLS = [get_cpu_usage, get_memory_usage, get_disk_usage]
