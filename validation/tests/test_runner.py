"""The runner's provenance helpers, pinned. No git or BLAST needed."""
from validation.valkit.runner import porcelain_paths


def test_dirty_file_names_survive_the_stripped_first_line():
    # _cmd strips git's output, so a first " M path" line arrives as "M path";
    # cutting three characters turned app/config/... into pp/config/...
    status = "M app/config/virus_alias_registry.json\n?? app/config/jev_alias.json\n M validation/x.py\nMM app/src/a.py"
    assert porcelain_paths(status) == [
        "app/config/jev_alias.json", "app/config/virus_alias_registry.json", "app/src/a.py", "validation/x.py",
    ]
    assert porcelain_paths("") == []
