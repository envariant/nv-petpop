"""The breeds table the kiosk lists follows data/breeds/{species}.json on every start."""
from backend.api.db import BreedRow, seed_breeds, session_factory
from petpop_core.breeds import all_breeds
from sqlalchemy import select


def test_an_old_breeds_table_is_brought_up_to_the_file(tmp_path):
    factory = session_factory(f"sqlite:///{tmp_path / 'petpop.db'}")
    first = all_breeds("dog")[0]
    with factory() as db:   # a database seeded from an older list: one breed only, a stale label, a breed since dropped
        db.add(BreedRow(id=first["id"], species="dog", label="Old label", preset={}, prompt_hint=""))   # no short label
        db.add(BreedRow(id="gone_breed", species="dog", label="Gone", preset={}, prompt_hint=""))
        db.commit()
    seed_breeds(factory)
    seed_breeds(factory)   # and again: nothing more changes
    for species in ("dog", "cat"):
        want = {b["id"]: b for b in all_breeds(species)}
        with factory() as db:
            rows = {r.id: r for r in db.scalars(select(BreedRow).where(BreedRow.species == species))}
        assert set(rows) == set(want)
        assert all(rows[i].label == b["label"] and rows[i].short_label == b["short_label"] and rows[i].preset == b["preset"]
                   for i, b in want.items())
    assert len(all_breeds("dog")) >= 130   # every head in the library, and mixed
