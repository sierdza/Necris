"""Tests for short contact codes."""

import re

import pytest

from common.identity import Identity
from common.shortcode import (
    CODE_LENGTH,
    InvalidShortCode,
    code_matches,
    format_code,
    normalize_code,
    short_code,
)


@pytest.fixture
def bob():
    return Identity.generate()


@pytest.fixture
def eve():
    return Identity.generate()


def test_code_has_12_base32_characters(bob):
    assert re.fullmatch(r"[A-Z2-7]{12}", short_code(bob.id))


def test_code_is_stable_for_the_same_id(bob):
    assert short_code(bob.id) == short_code(bob.id.upper())


def test_different_ids_get_different_codes():
    codes = {short_code(Identity.generate().id) for _ in range(200)}
    assert len(codes) == 200


def test_display_form_has_three_groups(bob):
    assert re.fullmatch(r"[A-Z2-7]{4}-[A-Z2-7]{4}-[A-Z2-7]{4}", format_code(short_code(bob.id)))


@pytest.mark.parametrize(
    "typed",
    ["k7qm-4xpa-3trd", "K7QM 4XPA 3TRD", " k7qm4xpa3trd\n", "K7QM-4XPA-3TRD"],
)
def test_input_ignores_dashes_spaces_and_case(typed):
    assert normalize_code(typed) == "K7QM4XPA3TRD"


@pytest.mark.parametrize(
    "bad", ["", "K7QM-4XPA", "K7QM-4XPA-3TRDX", "K7QM-4XPA-9TR0", "K7QM-4XPA-9TR!"]
)
def test_malformed_code_is_rejected(bad):
    with pytest.raises(InvalidShortCode):
        normalize_code(bad)


def test_code_matches_the_id_it_came_from(bob):
    assert code_matches(bob.id, format_code(short_code(bob.id)).lower())


def test_substituted_id_does_not_match_the_code(bob, eve):
    """A dishonest server answers Bob's code with Eve's ID - the client must notice."""
    assert not code_matches(eve.id, short_code(bob.id))


def test_code_length_constant(bob):
    assert len(short_code(bob.id)) == CODE_LENGTH
