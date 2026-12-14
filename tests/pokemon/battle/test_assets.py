from pathlib import Path
from shutil import copyfile, which
from subprocess import run

import pytest

from rulehall.core.validation import Refusal
from rulehall.engines.pokemon.battle import battling
from rulehall.engines.pokemon.battle.battling import ASSETS_HINT, ASSETS_VERSION, ShowdownBattles
from rulehall.engines.pokemon.battle.simulator import SHOWDOWN


def test_a_marker_with_an_old_assets_version_refuses_a_battle_with_the_hint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    simulator = tmp_path / "pokemon-showdown"
    simulator.touch()
    monkeypatch.setattr(battling, "SIMULATOR", simulator)
    marker = tmp_path / "complete"
    monkeypatch.setattr(battling, "ASSETS_COMPLETE", marker)

    with pytest.raises(Refusal, match="not fetched") as missing:
        ShowdownBattles().simulator_argv()
    marker.write_text("1\n")
    with pytest.raises(Refusal) as old:
        ShowdownBattles().simulator_argv()
    marker.write_text(ASSETS_VERSION.read_text())

    assert str(missing.value) == str(old.value) == ASSETS_HINT
    assert ShowdownBattles().simulator_argv()[0] == "node"


@pytest.mark.skipif(which("node") is None, reason="Node is needed to run the asset downloader")
def test_fetching_only_battledata_does_not_complete_asset_setup(tmp_path: Path) -> None:
    showdown = tmp_path / "src/rulehall/engines/pokemon/showdown"
    package = showdown / "node_modules/pokemon-showdown"
    package.mkdir(parents=True)
    (package / "index.js").write_text("module.exports = {};")
    (showdown.parent / "dex.json").write_text('{"species": {}, "moves": {}}')
    (showdown.parent / "avatars.json").write_text("{}")
    for name in ("fetch-assets.js", "net.js"):
        copyfile(SHOWDOWN / name, showdown / name)

    stub = tmp_path / "stub-fetch.cjs"
    stub.write_text("""
        globalThis.fetch = async (url) => {
          if (url !== "https://play.pokemonshowdown.com/js/battledata.js") {
            throw new Error(`unexpected download: ${url}`);
          }
          return {
            status: 200,
            arrayBuffer: async () => Buffer.from("BattlePokemonIconIndexes={test:100+2}"),
          };
        };
    """)
    run(
        ["node", "--require", str(stub), str(showdown / "fetch-assets.js"), "--battledata-only"],
        check=True,
        timeout=15,
    )
    assets = tmp_path / "vendor/showdown"
    battledata = assets / "js/battledata.js"
    assert battledata.read_text() == "BattlePokemonIconIndexes={test:100+2}"
    assert [file for file in assets.rglob("*") if file.is_file()] == [battledata]
