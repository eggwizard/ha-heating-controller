"""Presentation only: derive state images without changing heating policy."""

ICON_RESOURCE_PATH = "/heating_controller/state_icons/v0.1.3"


def state_picture(program, actual, now):
    """Use the observed source HVAC mode, not the requested service result.

    The orange floor and arrow describe an active cyclic program, not a
    measured floor temperature. Orange waves mean reported Heat mode, not
    necessarily verified water flow. Unavailable sources use HA's fallback.
    """
    if actual not in ("off", "heat"):
        return None
    cyclic = program.phase(now) in ("heating_window", "resting")
    if cyclic:
        name = "cycle_heat" if actual == "heat" else "cycle_rest"
    else:
        name = "heat" if actual == "heat" else "off"
    return f"{ICON_RESOURCE_PATH}/{name}.png"
