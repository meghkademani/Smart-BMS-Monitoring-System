"""
Hardware Abstraction Layer - Base Interface for BMS Protection Circuits.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any


class HardwareInterface(ABC):
    """
    Abstract interface for physical or simulated battery protection hardware.
    Real implementations (e.g. Serial, MQTT, CAN bus, GPIO) must inherit from this class.
    """

    @abstractmethod
    def open_relay(self) -> bool:
        """Cut pack power by opening the main contactor / high-voltage relay."""
        pass

    @abstractmethod
    def close_relay(self) -> bool:
        """Restore pack power by closing the contactor."""
        pass

    @abstractmethod
    def cut_charging(self) -> bool:
        """Signal the onboard charger or BMS charge FET to halt charging."""
        pass

    @abstractmethod
    def reduce_load(self, percent: int = 50) -> bool:
        """Instruct motor controller / inverter to derate current by percent."""
        pass

    @abstractmethod
    def enable_cooling(self) -> bool:
        """Engage pack cooling fan or active chiller circuit."""
        pass

    @abstractmethod
    def sound_buzzer(self) -> bool:
        """Sound the acoustic warning buzzer."""
        pass

    @abstractmethod
    def emergency_shutdown(self) -> bool:
        """
        Execute fail-safe emergency shutdown:
        Open contactor, cut charger, derate load 100%, and enable maximum cooling.
        """
        pass

    @abstractmethod
    def get_status(self) -> Dict[str, Any]:
        """Return real-time hardware actuator and circuit states."""
        pass
