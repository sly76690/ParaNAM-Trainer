"""Budgeted acquisition sessions with independent validation."""

from dataclasses import dataclass, field, asdict
from copy import deepcopy

from .acquisition_intelligence import plan_acquisitions
from .capture_manager import key
from .rig_context_registry import payload_hash


@dataclass
class SessionPlan:

    train: list = field(default_factory=list)
    validation: list = field(default_factory=list)
    requested_budget: int = 0
    remaining_after_session: int = 0
    existing_train: int = 0
    existing_validation: int = 0
    planning_metadata: dict = field(default_factory=dict)

    @property
    def planned_count(self):

        return len(self.train) + len(self.validation)

    def to_dict(self):

        result = asdict(self)

        if not result["planning_metadata"]:
            result.pop("planning_metadata")

        return result


def plan_session(
    project,
    existing_train,
    existing_validation,
    budget,
    *,
    validation_count=0,
    reserved=(),
    weights=None,
    max_grid=50000,
    hardware_profile=None,
    preference_strength=0.0,
    validation_preference_strength=0.0,
):

    for name, value in (
        ("budget", budget),
        ("validation_count", validation_count),
    ):

        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
        ):
            raise ValueError(f"Invalid {name}")

    if validation_count > budget:

        raise ValueError(
            "Validation count exceeds session budget"
        )

    train = deepcopy(list(existing_train))
    validation = deepcopy(list(existing_validation))
    reserved = deepcopy(list(reserved))

    train_keys = {key(point) for point in train}
    validation_keys = {key(point) for point in validation}

    if train_keys & validation_keys:

        raise ValueError(
            "Existing train/validation coordinates overlap"
        )

    covered = train + validation

    # Reserve independent validation coordinates first.

    validation_plan = plan_acquisitions(
        project,
        covered,
        validation_count,
        reserved=reserved,
        weights=weights,
        max_grid=max_grid,
        hardware_profile=hardware_profile,
        preference_strength=validation_preference_strength,
    )

    new_validation = validation_plan.proposals

    # Validation settings are never proposed for training.

    training_plan = plan_acquisitions(
        project,
        covered,
        budget - len(new_validation),
        reserved=reserved + new_validation,
        weights=weights,
        max_grid=max_grid,
        hardware_profile=hardware_profile,
        preference_strength=preference_strength,
    )

    metadata = {}

    if hardware_profile is not None:

        metadata = {
            "algorithm": "geometric-maximin-advisory-v1",
            "policy": "human-in-control",
            "hardware_profile": {
                "profile_id": hardware_profile["profile_id"],
                "revision": hardware_profile["revision"],
                "sha256": payload_hash(hardware_profile),
                "snapshot": deepcopy(hardware_profile),
            },
            "preference_strength": float(
                preference_strength
            ),
            "validation_preference_strength": float(
                validation_preference_strength
            ),
            "weights": deepcopy(weights or {}),
            "preferences_are_restrictive": False,
        }

    return SessionPlan(
        train=training_plan.proposals,
        validation=new_validation,
        requested_budget=budget,
        remaining_after_session=(
            training_plan.remaining_after_session
        ),
        existing_train=len(train_keys),
        existing_validation=len(validation_keys),
        planning_metadata=metadata,
    )
