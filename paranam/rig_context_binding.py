"""Rig context associations for projects and individual captures."""

from __future__ import annotations

from copy import deepcopy

from .rig_context_registry import RigContextRegistry, payload_hash


PROJECT_KEY = "sly_active_rig_context"
CAPTURE_KEY = "sly_rig_context"
BINDING_VERSION = 1


def context_reference(context):

    return {
        "version": BINDING_VERSION,
        "context_id": context.context_id,
        "fingerprint": context.fingerprint(),
        "metadata_sha256": payload_hash(context.to_dict()),
    }


def resolve_reference(reference, registry):

    if reference.get("version") != BINDING_VERSION:
        raise ValueError("Unsupported rig context binding")

    context = registry.load(reference["context_id"])

    if context_reference(context) != reference:
        raise ValueError("Rig context reference integrity failure")

    return context


def activate_context(project, identity, registry=None):

    registry = registry or RigContextRegistry()
    context = registry.load(identity)

    registry.history(identity)

    controls = {
        control.name
        for control in project.control_specs()
    }

    if controls != set(context.variable_settings):
        raise ValueError(
            "Rig context variables do not match project controls"
        )

    reference = context_reference(context)

    project.user_metadata[PROJECT_KEY] = deepcopy(reference)

    return reference


def active_reference(project, registry=None):

    reference = project.user_metadata.get(PROJECT_KEY)

    if reference is None:
        return None

    registry = registry or RigContextRegistry()

    context = resolve_reference(reference, registry)

    registry.history(context.context_id)

    controls = {
        control.name
        for control in project.control_specs()
    }

    if controls != set(context.variable_settings):
        raise ValueError(
            "Active rig context no longer matches project controls"
        )

    return deepcopy(reference)


def bind_physical_capture(entry, reference):

    if entry.status != "captured":
        raise ValueError(
            "Only completed acquisitions can receive a binding"
        )

    # A successful physical recapture supersedes the previous
    # recording's provenance, never the registered rig itself.
    entry.user_metadata.pop("virtual_reamp", None)
    entry.user_metadata.pop(CAPTURE_KEY, None)

    if reference is not None:

        entry.user_metadata[CAPTURE_KEY] = {
            "origin": "physical",
            "context": deepcopy(reference),
        }


def capture_reference(entry):

    binding = entry.user_metadata.get(CAPTURE_KEY)

    return deepcopy(binding) if binding is not None else None


def clear_active_context(project):

    project.user_metadata.pop(PROJECT_KEY, None)
