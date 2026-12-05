"""Human-controlled editing of proposed acquisition sessions."""

from copy import deepcopy
from math import isfinite
from numbers import Real

from .acquisition_session import SessionPlan
from .capture_manager import (
    key,
    validate_native_coordinates,
)
from .hardware_acquisition_policy import (
    require_physical_compatibility,
)


class ManualAcquisitionEditor:

    def __init__(
        self,
        project,
        plan,
        *,
        existing_train=(),
        existing_validation=(),
        reserved=(),
        hardware_profile=None,
    ):

        self.project = project.model_copy(deep=True)

        self.original = deepcopy(plan)
        self.plan = deepcopy(plan)

        self.hardware_profile = deepcopy(
            hardware_profile
        )

        self.occupied = {
            key(point)
            for point in (
                list(existing_train)
                + list(existing_validation)
                + list(reserved)
            )
        }

        self.history = []

        self.initial_capacity = (
            plan.planned_count
            + plan.remaining_after_session
        )

    def rows(self, split):

        if split not in ("train", "validation"):
            raise ValueError("Invalid acquisition split")

        return getattr(self.plan, split)

    def coordinates(self, values):

        for value in values.values():

            if isinstance(value, bool):
                raise ValueError("Invalid coordinate")

            if isinstance(value, Real) and not isfinite(value):
                raise ValueError("Invalid coordinate")

        valid = validate_native_coordinates(
            self.project,
            values,
        )

        if self.hardware_profile is not None:

            numeric_values = {
                name: value
                for name, value in valid.items()
                if isinstance(value, Real)
                and not isinstance(value, bool)
            }

            require_physical_compatibility(
                self.hardware_profile,
                numeric_values,
            )

        return valid

    def unique(self, point, *, ignore=None):

        identity = key(point)

        if identity in self.occupied:

            raise ValueError(
                "Coordinate already captured or reserved"
            )

        for split in ("train", "validation"):

            for index, current in enumerate(
                self.rows(split)
            ):

                if ignore == (split, index):
                    continue

                if key(current) == identity:

                    raise ValueError(
                        "Duplicate acquisition coordinate"
                    )

    def checked_index(self, split, index):

        rows = self.rows(split)

        if (
            type(index) is not int
            or not 0 <= index < len(rows)
        ):
            raise IndexError("Invalid acquisition row")

        return rows

    def update_counts(self):

        self.plan.remaining_after_session = max(
            0,
            self.initial_capacity
            - self.plan.planned_count,
        )

    def add(self, split, coordinates):

        rows = self.rows(split)

        point = self.coordinates(coordinates)

        self.unique(point)

        rows.append(point)

        self.history.append({
            "action": "add",
            "split": split,
            "coordinates": deepcopy(point),
        })

        self.update_counts()

    def remove(self, split, index):

        rows = self.checked_index(split, index)

        point = rows.pop(index)

        self.history.append({
            "action": "remove",
            "split": split,
            "coordinates": deepcopy(point),
        })

        self.update_counts()

    def replace(self, split, index, coordinates):

        rows = self.checked_index(split, index)

        point = self.coordinates(coordinates)

        self.unique(
            point,
            ignore=(split, index),
        )

        previous = deepcopy(rows[index])

        if previous == point:
            return

        rows[index] = point

        self.history.append({
            "action": "replace",
            "split": split,
            "previous": previous,
            "coordinates": deepcopy(point),
        })

    def move(self, split, index, target_split):

        rows = self.checked_index(split, index)
        target = self.rows(target_split)

        if split == target_split:
            return

        point = rows[index]

        self.unique(
            point,
            ignore=(split, index),
        )

        rows.pop(index)
        target.append(point)

        self.history.append({
            "action": "move",
            "from": split,
            "to": target_split,
            "coordinates": deepcopy(point),
        })

    def reset(self):

        self.plan = deepcopy(self.original)
        self.history.clear()

    def finalize(self):

        result = deepcopy(self.plan)

        if self.history:

            result.planning_metadata[
                "manual_selection"
            ] = {
                "policy": "human-in-control",
                "original_plan": self.original.to_dict(),
                "operations": deepcopy(self.history),
                "original_budget": (
                    self.original.requested_budget
                ),
                "final_capture_count": (
                    result.planned_count
                ),
            }

        return result
