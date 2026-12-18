"""Tools available to the assistant. Add a tool by writing one file and listing it here."""
from ..contract import Services
from ..registry import Registry
from .advice import GenerateIrrigationAdvice
from .crop_knowledge import CheckFertiliserPlan, GetCropGuidance
from .data import CheckDataSources, GetFieldData
from .location import SearchLocation
from .overview import GetFieldEnvironment
from .receipt import ExplainScientificResult
from .scenarios import CompareIrrigationScenarios
from .season import CheckFrostAndSeason


def build_registry(services: Services) -> Registry:
    return Registry(services, [SearchLocation(), GetFieldEnvironment(), GenerateIrrigationAdvice(),
                               CompareIrrigationScenarios(), ExplainScientificResult(),
                               CheckFrostAndSeason(), GetCropGuidance(), CheckFertiliserPlan(),
                               GetFieldData(), CheckDataSources()])
