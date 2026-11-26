"""Shared pytest fixtures.

The payment gateway is given a seeded ``random.Random`` so that every test
run produces the same authorisation codes (repeatable tests).
"""

import random

import pytest

from greenroots.models.enums import ConcessionReason, FacilityType, MembershipType
from greenroots.sample_data import load_sample_data
from greenroots.services.payment_gateway import SimulatedPaymentGateway
from greenroots.services.system import GreenRootsSystem


class Context:
    """Simple holder for the objects created by the ``ctx`` fixture."""


@pytest.fixture
def system() -> GreenRootsSystem:
    return GreenRootsSystem(today="2026-12-01", gateway=SimulatedPaymentGateway(rng=random.Random(42)))


@pytest.fixture
def ctx(system) -> Context:
    """One site with three facilities, three plots, a manager and two members."""
    c = Context()
    c.system = system
    c.manager = system.members.register_site_manager("Helen", "Okafor", "helen@example.com", "020 7946 0101")
    c.site = system.sites.create_site("Riverside", "Riverside Road, TW1", "Test site", c.manager.person_id)
    for name in ("Water point", "Tool shed", "Toilet"):
        system.sites.add_facility(c.site.site_id, name, FacilityType.OTHER)
    c.plot_a1 = system.sites.add_plot(c.site.site_id, "A1", 250, "North")
    c.plot_a2 = system.sites.add_plot(c.site.site_id, "A2", 100, "North")
    c.plot_a3 = system.sites.add_plot(c.site.site_id, "A3", 125, "South")
    c.standard = system.members.register_plot_holder(
        "Amira", "Hassan", "amira@example.com", "07700 900201", "1 Road, Twickenham",
        registration_date="2025-01-01",
    )
    c.concession = system.members.register_plot_holder(
        "George", "Whitfield", "george@example.com", "07700 900204", "2 Street, Twickenham",
        MembershipType.CONCESSIONARY, ConcessionReason.SENIOR_CITIZEN, registration_date="2025-01-01",
    )
    return c


@pytest.fixture
def sample_system(system) -> GreenRootsSystem:
    load_sample_data(system)
    return system
