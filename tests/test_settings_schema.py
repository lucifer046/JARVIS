"""The settings schema the phone's Advanced section is drawn from (v1.32, D175): one valid row per setting."""

from jarvis.core import config
from jarvis.ipc import settings_schema


def test_every_setting_has_a_row_with_a_valid_kind():
    rows = settings_schema.schema()
    keys = {f"{section}.{name}" for section, values in config.DEFAULTS.items() for name in values}
    assert {r["key"] for r in rows} == keys and len(rows) == len(keys)
    for row in rows:
        assert row["kind"] in settings_schema.KINDS, row
        if row["kind"] == "choice":  # the default is one of the choices, or the screen could not show it
            assert len(row["choices"]) >= 2 and row["default"] in row["choices"], row
        if "min" in row:
            assert row["kind"] in ("int", "float") and row["min"] <= row["default"] <= row["max"], row
    assert set(settings_schema.ROWS) <= keys  # no row for a setting that no longer exists


def test_protected_rows_are_marked():
    rows = {r["key"]: r for r in settings_schema.schema()}
    assert rows["safety.level"]["protected"] and rows["phone.enabled"]["protected"]
    assert all(r["protected"] for k, r in rows.items() if k.startswith("phone."))
    assert not rows["voice.name"]["protected"] and rows["voice.name"]["kind"] == "choice"
    assert rows["voice.speed"]["kind"] == "float" and rows["memory.enabled"]["kind"] == "bool"
