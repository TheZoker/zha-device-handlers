"""SONOFF S60ZBTPF - Smart Socket with power measurement fix.

This device has a quirk where it continues to report active power consumption
even when the socket is turned off. This quirk fixes that by, when the
`on_off` state becomes False, setting `active_power` and `rms_current` to 0
and `rms_voltage` to `uint16.non_value`, and by blocking subsequent updates
to these three attributes while the socket remains off.
"""

from typing import Any

from zigpy.quirks import CustomCluster
from zigpy.quirks.v2 import QuirkBuilder
from zigpy.quirks.v2.homeassistant import (
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfPower,
)
from zigpy.quirks.v2.homeassistant.number import NumberDeviceClass
import zigpy.types as t
from zigpy.zcl import foundation
import zigpy.zcl.foundation as zcl_f
from zigpy.zcl.clusters.general import OnOff
from zigpy.zcl.clusters.homeautomation import ElectricalMeasurement
from zigpy.zcl.clusters.smartenergy import Metering

class SonoffS60ManufacturerCluster(CustomCluster):
    """Custom Sonoff manufacturer cluster for protection & overload settings."""

    cluster_id = 0xFC11
    manufacturer_id_override: t.uint16_t = foundation.ZCLHeader.NO_MANUFACTURER_ID

    class AttributeDefs(foundation.BaseAttributeDefs):
        outlet_control_protect_setting = foundation.ZCLAttributeDef(id=0x7007, type=t.uint8_t)
        ac_current_max_overload_enable = foundation.ZCLAttributeDef(id=0x700C, type=t.uint8_t)
        ac_voltage_max_overload_enable = foundation.ZCLAttributeDef(id=0x700E, type=t.uint8_t)
        ac_power_max_overload_enable = foundation.ZCLAttributeDef(id=0x7010, type=t.uint8_t)

        ac_current_max_overload = foundation.ZCLAttributeDef(id=0x700D, type=t.uint32_t)
        ac_voltage_max_overload = foundation.ZCLAttributeDef(id=0x700F, type=t.uint32_t)
        ac_power_max_overload = foundation.ZCLAttributeDef(id=0x7011, type=t.uint32_t)

    class ServerCommandDefs(zcl_f.BaseCommandDefs):
        self_test: Final = zcl_f.ZCLCommandDef(
            id=0x00,
            schema={"identify_time": t.uint8_t}
        )

class SonoffS60OnOff(CustomCluster, OnOff):
    """Custom OnOff cluster that resets power readings when the socket is turned off."""

    def _update_attribute(
        self, attrid: int | t.uint16_t | foundation.ZCLAttributeDef, value: Any
    ) -> None:
        """Reset attributes to zero when the socket is turned off."""
        if (
            self.find_attribute(attrid) == OnOff.AttributeDefs.on_off
            and value == t.Bool.false
        ):
            self.endpoint.electrical_measurement.update_attribute(
                ElectricalMeasurement.AttributeDefs.active_power.id, 0
            )
            self.endpoint.electrical_measurement.update_attribute(
                ElectricalMeasurement.AttributeDefs.rms_current.id, 0
            )
            self.endpoint.electrical_measurement.update_attribute(
                ElectricalMeasurement.AttributeDefs.rms_voltage.id,
                foundation.DataType.uint16.non_value,
            )

        super()._update_attribute(attrid, value)


class SonoffS60ElectricalMeasurement(CustomCluster, ElectricalMeasurement):
    """Custom ElectricalMeasurement cluster that prevents power updates when the socket is turned off."""

    def _update_attribute(
        self, attrid: int | t.uint16_t | foundation.ZCLAttributeDef, value: Any
    ) -> None:
        """Prevent updates when the socket is turned off."""
        if (
            self.endpoint.on_off.get(OnOff.AttributeDefs.on_off.id) == t.Bool.false
            # we should always get the ID here, but just in case, check for def too
            and self.find_attribute(attrid)
            in (
                ElectricalMeasurement.AttributeDefs.active_power,
                ElectricalMeasurement.AttributeDefs.rms_current,
                ElectricalMeasurement.AttributeDefs.rms_voltage,
            )
        ):
            return

        super()._update_attribute(attrid, value)


(
    QuirkBuilder("SONOFF", "S60ZBTPF")
    .applies_to("SONOFF", "S60ZBTPG")
    .replaces(SonoffS60OnOff)
    .replaces(SonoffS60ElectricalMeasurement)
    .replaces(SonoffS60ManufacturerCluster)
    # Switches
    .switch(
        SonoffS60ManufacturerCluster.AttributeDefs.outlet_control_protect_setting.name,
        SonoffS60ManufacturerCluster.cluster_id,
        translation_key="outlet_control_protect_setting",
        fallback_name="Outlet control protect setting",
    )
    .switch(
        SonoffS60ManufacturerCluster.AttributeDefs.ac_current_max_overload_enable.name,
        SonoffS60ManufacturerCluster.cluster_id,
        translation_key="ac_current_max_overload_enable",
        fallback_name="AC current max overload enable",
    )
    .switch(
        SonoffS60ManufacturerCluster.AttributeDefs.ac_voltage_max_overload_enable.name,
        SonoffS60ManufacturerCluster.cluster_id,
        translation_key="ac_voltage_max_overload_enable",
        fallback_name="AC voltage max overload enable",
    )
    .switch(
        SonoffS60ManufacturerCluster.AttributeDefs.ac_power_max_overload_enable.name,
        SonoffS60ManufacturerCluster.cluster_id,
        translation_key="ac_power_max_overload_enable",
        fallback_name="AC power max overload enable",
    )
    # Numbers - These already had device_class or we add translation_key
    .number(
        SonoffS60ManufacturerCluster.AttributeDefs.ac_current_max_overload.name,
        SonoffS60ManufacturerCluster.cluster_id,
        min_value=0.1,
        max_value=17.0,
        step=0.1,
        unit=UnitOfElectricCurrent.AMPERE,
        multiplier=0.001,
        device_class=NumberDeviceClass.CURRENT,
        fallback_name="AC current max overload",
    )
    .number(
        SonoffS60ManufacturerCluster.AttributeDefs.ac_voltage_max_overload.name,
        SonoffS60ManufacturerCluster.cluster_id,
        min_value=165.0,
        max_value=277.0,
        step=1.0,
        unit=UnitOfElectricPotential.VOLT,
        multiplier=0.001,
        translation_key="ac_voltage_max_overload", # Added key here
        fallback_name="AC voltage max overload",
    )
    .number(
        SonoffS60ManufacturerCluster.AttributeDefs.ac_power_max_overload.name,
        SonoffS60ManufacturerCluster.cluster_id,
        min_value=0.1,
        max_value=4000.0,
        step=0.1,
        unit=UnitOfPower.WATT,
        multiplier=0.001,
        device_class=NumberDeviceClass.POWER,
        fallback_name="AC power max overload",
    )
    # firmware v2.0.2 reports instantaneous_demand as supported, always with value 0
    .prevent_default_entity_creation(
        endpoint_id=1,
        cluster_id=Metering.cluster_id,
        unique_id_suffix="instantaneous_demand",
    )
    .add_to_registry()
)
