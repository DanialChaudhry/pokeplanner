import pytest

from platinum.domain import MoveSlot, Pokemon, Stats, Trainer


@pytest.fixture
def player():
    """Provide a starter with fixed observed stats for reproducible battle tests."""
    return Pokemon(
        id="starter",
        species_id=393,
        nickname="Pip",
        level=10,
        types=("water",),
        stats=Stats(hp=32, attack=16, defense=17, special_attack=20, special_defense=18, speed=14),
        hp=32,
        ability="torrent",
        status="healthy",
        moves=(
            MoveSlot(move="pound", pp=35),
            MoveSlot(move="growl", pp=40),
            MoveSlot(move="water-gun", pp=25),
        ),
    )


@pytest.fixture
def trainer():
    """Build a synthetic opponent shared by the engine and adapter tests."""
    enemy = Pokemon(
        id="synthetic-enemy",
        species_id=396,
        level=5,
        types=("normal", "flying"),
        stats=Stats(hp=20, attack=10, defense=8, special_attack=7, special_defense=8, speed=10),
        hp=20,
        ability="keen-eye",
        status="healthy",
        moves=(
            MoveSlot(move="tackle", pp=35),
            MoveSlot(move="growl", pp=40),
            MoveSlot(move="quick-attack", pp=30),
        ),
    )
    return Trainer(
        id="synthetic-1",
        name="Synthetic sparring partner",
        team=(enemy,),
        ai_flags=("Basic",),
        provenance="hand-authored-synthetic-v1",
    )
