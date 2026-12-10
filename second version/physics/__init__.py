"""Moteur de lois physiques réelles pour Depthinkers v2."""

from physics.physical_laws import (
    ElectromechanicalPowerModel,
    FickAdvectionDiffusion2D,
    NewtonDynamicsAndPotentialField,
    ThermalRadiationModel,
    UltrasonicAcousticsModel,
)

__all__ = [
    "FickAdvectionDiffusion2D",
    "ThermalRadiationModel",
    "UltrasonicAcousticsModel",
    "NewtonDynamicsAndPotentialField",
    "ElectromechanicalPowerModel",
]
